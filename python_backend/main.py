import asyncio
import base64
import json
import logging
import os
from pathlib import Path
import time

import cv2
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app_settings import app_settings
from api.routes import router as api_router
from camera.manager import CameraManager
from config.settings import API_HOST, API_PORT
from database.db import init_db
from detection.processor import DetectionProcessor, annotate_frame
from events.store import EventStore
from events.visits import ZoneVisitManager
from notifications.telegram import (
    TelegramMediaQueue,
    TelegramNotifier,
)
from tracking.object_tracker import ObjectTracker
from zones.manager import ZoneManager

data_dir = Path(
    os.environ.get(
        'LIVE_MONITORING_DATA_DIR',
        str(Path(__file__).resolve().parent),
    )
)
load_dotenv(data_dir / '.env')

app = FastAPI(title='Live Monitoring Object Detection API')
app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_methods=['*'],
    allow_headers=['*'],
)
app.include_router(api_router)

camera_manager = CameraManager()
processor = DetectionProcessor()
tracker = ObjectTracker()
event_store = EventStore()
zone_visit_manager = ZoneVisitManager(event_store)
processor.set_frame_callback(zone_visit_manager.record_camera_frame)
zone_manager = ZoneManager()
telegram_notifier = TelegramNotifier()
connected_clients = {'monitoring': set(), 'events': set()}
monitoring_preview_clients = set()
telegram_photo_queue = TelegramMediaQueue()
telegram_workers = []
logger = logging.getLogger(__name__)
TELEGRAM_SEND_INTERVAL_SECONDS = 1
DETECTION_LOOP_INTERVAL_SECONDS = 0.2
MONITORING_PREVIEW_INTERVAL_SECONDS = 1 / 10
MONITORING_PREVIEW_MAX_DIMENSION = 1280
monitoring_camera_state = {}


def _detection_loop_sleep_duration(loop_duration):
    if loop_duration >= DETECTION_LOOP_INTERVAL_SECONDS:
        return DETECTION_LOOP_INTERVAL_SECONDS
    return DETECTION_LOOP_INTERVAL_SECONDS - loop_duration


def _prepare_monitoring_camera_preview(camera_id, camera_name, zones):
    previous_state = monitoring_camera_state.get(camera_id)
    state = (
        camera_name,
        previous_state[1] if previous_state is not None else [],
        zones,
    )
    monitoring_camera_state[camera_id] = state
    return state


@app.on_event('startup')
async def startup_event():
    init_db()
    camera_manager.disconnect_all()
    telegram_workers.append(
        asyncio.create_task(telegram_sender_worker())
    )
    asyncio.create_task(background_detection_loop())
    asyncio.create_task(background_preview_loop())


async def telegram_sender_worker():
    while True:
        media_type, media, caption = await telegram_photo_queue.get()
        try:
            sender = (
                telegram_notifier.send_photo
                if media_type == 'photo'
                else telegram_notifier.send_video
            )
            delivered = await asyncio.to_thread(sender, media, caption)
            if not delivered:
                logger.warning('Telegram %s was not delivered.', media_type)
            else:
                for ws in tuple(connected_clients['monitoring']):
                    try:
                        await ws.send_json({'type': 'telegram_media_sent'})
                    except Exception:
                        connected_clients['monitoring'].discard(ws)
        except Exception:
            logger.exception(
                'Telegram %s delivery failed unexpectedly.',
                media_type,
            )
        finally:
            telegram_photo_queue.task_done()
        await asyncio.sleep(TELEGRAM_SEND_INTERVAL_SECONDS)


async def notify_detection_captured():
    for ws in tuple(connected_clients['monitoring']):
        try:
            await ws.send_json({'type': 'detection_captured'})
        except Exception:
            connected_clients['monitoring'].discard(ws)


async def publish_event(payload):
    for ws in tuple(connected_clients['events']):
        try:
            await ws.send_json(payload)
        except Exception:
            connected_clients['events'].discard(ws)
    if not (
        payload.get('event_type') == 'ENTER'
        and payload.get('video_path')
    ):
        await notify_detection_captured()


async def publish_events(events):
    for payload in events:
        await publish_event(payload)


def enqueue_telegram_media(media_items):
    if not telegram_notifier.enabled:
        return
    for item in media_items:
        if item['type'] == 'photo':
            telegram_photo_queue.put_photo_nowait(
                item['data'],
                item['caption'],
            )
        elif item['type'] == 'video':
            telegram_photo_queue.put_video_nowait(
                item['data'],
                item['caption'],
            )


async def background_detection_loop():
    while True:
        loop_started_at = time.monotonic()
        try:
            cameras = camera_manager.list_cameras()
            settings = app_settings.get()
            zones_by_camera = {}
            for zone in zone_manager.list_zones():
                zones_by_camera.setdefault(zone['camera_id'], []).append(zone)
            connected_camera_ids = {
                camera['id'] for camera in cameras
                if camera['status'] == 'connected'
            }
            for camera in cameras:
                if camera['id'] not in connected_camera_ids:
                    processor.release(camera['id'])
                    tracker.reset_camera(camera['id'])
                    monitoring_camera_state.pop(camera['id'], None)
                    closed_events, media = zone_visit_manager.close_camera(
                        camera['id']
                    )
                    await publish_events(closed_events)
                    enqueue_telegram_media(media)
            for camera in cameras:
                if camera['status'] != 'connected':
                    continue
                camera_zones = zones_by_camera.get(camera['id'], [])
                _prepare_monitoring_camera_preview(
                    camera['id'],
                    camera['name'],
                    camera_zones,
                )
                detections, _ = await asyncio.to_thread(
                    processor.process,
                    camera['id'],
                    camera['source_url'],
                    camera_zones,
                    settings['confidence_threshold'],
                    encode_frame=False,
                )
                tracked = tracker.update(
                    detections,
                    camera_id=camera['id'],
                )
                monitoring_camera_state[camera['id']] = (
                    camera['name'],
                    tracked,
                    camera_zones,
                )
                snapshot_frame = processor.raw_frame_for_last_detection(
                    camera['id'],
                )
                frame_image = snapshot_frame
                if not settings['restricted_zone_protection']:
                    closed_events, media = zone_visit_manager.close_camera(
                        camera['id']
                    )
                    await publish_events(closed_events)
                    enqueue_telegram_media(media)
                    continue
                events, media = zone_visit_manager.process_frame(
                    camera['id'],
                    camera['name'],
                    camera_zones,
                    tracked,
                    frame_image,
                    frames_per_second=processor.frame_rate(camera['id']),
                    snapshot_frame=snapshot_frame,
                )
                await publish_events(events)
                enqueue_telegram_media(media)
        except Exception:
            logger.exception('Detection loop iteration failed')
        await asyncio.sleep(
            _detection_loop_sleep_duration(
                time.monotonic() - loop_started_at,
            ),
        )


async def background_preview_loop():
    while True:
        loop_started_at = time.monotonic()
        try:
            if monitoring_preview_clients:
                for camera_id, state in tuple(monitoring_camera_state.items()):
                    camera_name, detections, zones = state
                    frame_payload = await asyncio.to_thread(
                        _latest_monitoring_frame_payload,
                        camera_id,
                        camera_name,
                        detections,
                        zones,
                    )
                    if frame_payload is None:
                        continue
                    for ws in tuple(monitoring_preview_clients):
                        try:
                            await ws.send_json(frame_payload)
                        except Exception:
                            logger.exception(
                                'Could not send a monitoring preview frame.',
                            )
                            connected_clients['monitoring'].discard(ws)
                            monitoring_preview_clients.discard(ws)
        except Exception:
            logger.exception('Monitoring preview iteration failed')
        await asyncio.sleep(
            max(
                0.0,
                MONITORING_PREVIEW_INTERVAL_SECONDS
                - (time.monotonic() - loop_started_at),
            )
        )


def _latest_monitoring_frame_payload(
    camera_id,
    camera_name,
    detections,
    zones,
):
    frame = processor.latest_frame(camera_id)
    if frame is None:
        return None
    height, width = frame.shape[:2]
    scale = min(1.0, MONITORING_PREVIEW_MAX_DIMENSION / max(height, width))
    preview_detections = detections
    if scale < 1:
        frame = cv2.resize(
            frame,
            (round(width * scale), round(height * scale)),
            interpolation=cv2.INTER_AREA,
        )
        preview_detections = []
        for detection in detections:
            preview_detection = detection.copy()
            bbox = detection.get('bbox')
            if bbox and len(bbox) == 4:
                preview_detection['bbox'] = [
                    coordinate * scale for coordinate in bbox
                ]
            preview_detections.append(preview_detection)
    annotate_frame(frame, preview_detections, zones)
    encoded, jpeg = cv2.imencode(
        '.jpg',
        frame,
        [int(cv2.IMWRITE_JPEG_QUALITY), 92],
    )
    if not encoded:
        return None
    return _monitoring_frame_payload(
        camera_id,
        camera_name,
        detections,
        jpeg.tobytes(),
    )


def _monitoring_frame_payload(camera_id, camera_name, detections, frame):
    return {
        'type': 'frame',
        'camera_id': camera_id,
        'camera_name': camera_name,
        'detections': [
            {
                key: value
                for key, value in item.items()
                if not key.startswith('_')
            }
            for item in detections
        ],
        'frame': base64.b64encode(frame).decode('ascii') if frame else None,
    }


def _update_monitoring_preview_subscription(websocket, payload):
    if (
        not isinstance(payload, dict)
        or payload.get('type') != 'preview_subscription'
    ):
        return
    if payload.get('enabled') is True:
        monitoring_preview_clients.add(websocket)
    else:
        monitoring_preview_clients.discard(websocket)


@app.on_event('shutdown')
async def shutdown_event():
    for worker in telegram_workers:
        worker.cancel()
    if telegram_workers:
        await asyncio.gather(*telegram_workers, return_exceptions=True)
    telegram_workers.clear()
    zone_visit_manager.close_all()
    processor.close()
    camera_manager.disconnect_all()


@app.websocket('/ws/monitoring')
async def monitoring_ws(websocket: WebSocket):
    await websocket.accept()
    connected_clients['monitoring'].add(websocket)
    monitoring_preview_clients.add(websocket)
    try:
        while True:
            message = await websocket.receive_text()
            try:
                payload = json.loads(message)
            except json.JSONDecodeError:
                continue
            _update_monitoring_preview_subscription(websocket, payload)
    except WebSocketDisconnect:
        pass
    finally:
        connected_clients['monitoring'].discard(websocket)
        monitoring_preview_clients.discard(websocket)


@app.websocket('/ws/events')
async def events_ws(websocket: WebSocket):
    await websocket.accept()
    connected_clients['events'].add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connected_clients['events'].discard(websocket)


@app.get('/')
async def root():
    return {'status': 'ok', 'service': 'live-monitoring-api'}


@app.get('/health')
async def health():
    return {'status': 'ok'}


if __name__ == '__main__':
    import uvicorn
    uvicorn.run('main:app', host=API_HOST, port=API_PORT, reload=False)
