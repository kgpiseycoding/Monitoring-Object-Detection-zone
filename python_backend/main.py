import asyncio
import base64
from datetime import datetime
import logging
import os
from pathlib import Path
import time

import cv2
import numpy as np
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app_settings import app_settings
from api.routes import router as api_router
from camera.manager import CameraManager
from config.settings import API_HOST, API_PORT
from database.db import init_db
from detection.processor import DetectionProcessor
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
last_event_at = {}
telegram_photo_queue = TelegramMediaQueue()
telegram_workers = []
logger = logging.getLogger(__name__)
EVENT_COOLDOWN_SECONDS = 2
TELEGRAM_SEND_INTERVAL_SECONDS = 1


@app.on_event('startup')
async def startup_event():
    init_db()
    camera_manager.disconnect_all()
    telegram_workers.append(
        asyncio.create_task(telegram_sender_worker())
    )
    asyncio.create_task(background_detection_loop())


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
                    closed_events, media = zone_visit_manager.close_camera(
                        camera['id']
                    )
                    await publish_events(closed_events)
                    enqueue_telegram_media(media)
            for camera in cameras:
                if camera['status'] != 'connected':
                    continue
                camera_zones = zones_by_camera.get(camera['id'], [])
                detections, frame = await asyncio.to_thread(
                    processor.process,
                    camera['id'],
                    camera['source_url'],
                    camera_zones,
                    settings['confidence_threshold'],
                )
                tracked = tracker.update(
                    detections,
                    camera_id=camera['id'],
                )
                snapshot_frame = processor.raw_frame_for_last_detection(
                    camera['id'],
                )
                frame_image = (
                    cv2.imdecode(
                        np.frombuffer(frame, dtype=np.uint8),
                        cv2.IMREAD_COLOR,
                    )
                    if frame
                    else None
                )
                if connected_clients['monitoring']:
                    frame_payload = {
                        'type': 'frame',
                        'camera_id': camera['id'],
                        'camera_name': camera['name'],
                        'detections': [
                            {
                                key: value
                                for key, value in item.items()
                                if not key.startswith('_')
                            }
                            for item in tracked
                        ],
                        'frame': (
                            base64.b64encode(frame).decode('ascii')
                            if frame
                            else None
                        ),
                    }
                    for ws in tuple(connected_clients['monitoring']):
                        try:
                            await ws.send_json(frame_payload)
                        except Exception:
                            connected_clients['monitoring'].discard(ws)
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

                if not camera_zones:
                    now = time.monotonic()
                    for item in tracked:
                        event_key = (
                            camera['id'],
                            None,
                            item['object_name'],
                        )
                        if (
                            now - last_event_at.get(event_key, 0)
                            < EVENT_COOLDOWN_SECONDS
                        ):
                            continue
                        last_event_at[event_key] = now
                        payload = {
                            'camera_id': camera['id'],
                            'zone_id': None,
                            'camera_name': camera['name'],
                            'zone_name': 'Outside zones',
                            'object_name': item['object_name'],
                            'tracking_id': item['track_id'],
                            'confidence': item.get('confidence') or 0.0,
                            'event_type': 'ENTER',
                            'timestamp': datetime.utcnow().isoformat(),
                            'snapshot_path': None,
                            'video_path': None,
                        }
                        saved_event = event_store.add_event(
                            payload,
                            snapshot_bytes=frame,
                        )
                        payload.update(saved_event)
                        payload['camera_name'] = camera['name']
                        payload['zone_name'] = 'Outside zones'
                        await publish_event(payload)
        except Exception:
            logger.exception('Detection loop iteration failed')
        await asyncio.sleep(0.01 if connected_camera_ids else 0.1)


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
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connected_clients['monitoring'].discard(websocket)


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
