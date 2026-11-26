import asyncio
import base64
from datetime import datetime
import logging
import os
from pathlib import Path
import time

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
from notifications.telegram import (
    TelegramPhotoQueue,
    TelegramNotifier,
)
from tracking.byte_tracker import ByteTrackAdapter
from zones.geometry import detection_is_in_zone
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
tracker = ByteTrackAdapter()
event_store = EventStore()
zone_manager = ZoneManager()
telegram_notifier = TelegramNotifier()
connected_clients = {'monitoring': set(), 'events': set()}
last_event_at = {}
last_telegram_capture_at = {}
telegram_photo_queue = TelegramPhotoQueue()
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
        photo, caption = await telegram_photo_queue.get()
        try:
            delivered = await asyncio.to_thread(
                telegram_notifier.send_photo,
                photo,
                caption,
            )
            if not delivered:
                logger.warning('Telegram photo was not delivered.')
            else:
                for ws in tuple(connected_clients['monitoring']):
                    try:
                        await ws.send_json({'type': 'telegram_photo_sent'})
                    except Exception:
                        connected_clients['monitoring'].discard(ws)
        except Exception:
            logger.exception('Telegram photo delivery failed unexpectedly.')
        finally:
            telegram_photo_queue.task_done()
        await asyncio.sleep(TELEGRAM_SEND_INTERVAL_SECONDS)


async def notify_detection_captured():
    for ws in tuple(connected_clients['monitoring']):
        try:
            await ws.send_json({'type': 'detection_captured'})
        except Exception:
            connected_clients['monitoring'].discard(ws)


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
                tracked = tracker.update(detections)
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
                    continue
                for item in tracked:
                    enabled_zones = [zone for zone in camera_zones if zone['enabled']]
                    matching_zones = [
                        zone for zone in enabled_zones
                        if (not zone['selected_categories']
                            or item['object_name'] in zone['selected_categories'])
                        and detection_is_in_zone(item, zone)
                    ]
                    if not camera_zones:
                        matching_zones = [None]

                    for zone in matching_zones:
                        create_event = zone is None or zone['alert_enabled']
                        send_telegram = zone is not None and zone['telegram_enabled']
                        if not create_event and not send_telegram:
                            continue
                        event_key = (
                            camera['id'],
                            zone['id'] if zone else None,
                            item['object_name'],
                        )
                        now = time.monotonic()
                        timestamp = datetime.utcnow().isoformat()
                        event_captured = False
                        if create_event:
                            if (
                                now - last_event_at.get(event_key, 0)
                                >= EVENT_COOLDOWN_SECONDS
                            ):
                                last_event_at[event_key] = now
                                payload = {
                                    'camera_id': camera['id'],
                                    'zone_id': zone['id'] if zone else None,
                                    'camera_name': camera['name'],
                                    'zone_name': zone['name'] if zone else 'Outside zones',
                                    'object_name': item['object_name'],
                                    'tracking_id': item.get('track_id', item['tracking_id']),
                                    'confidence': item.get('confidence') or 0.0,
                                    'event_type': 'ENTER',
                                    'timestamp': timestamp,
                                    'snapshot_path': None,
                                }
                                saved_event = event_store.add_event(
                                    payload,
                                    snapshot_bytes=item.get('_snapshot_jpeg') or frame,
                                )
                                payload['id'] = saved_event['id']
                                payload['snapshot_path'] = saved_event['snapshot_path']
                                event_captured = True
                                for ws in tuple(connected_clients['events']):
                                    try:
                                        await ws.send_json(payload)
                                    except Exception:
                                        connected_clients['events'].discard(ws)
                                await notify_detection_captured()

                        if send_telegram:
                            caption = (
                                f"{item['object_name']} detected in {zone['name']}\n"
                                f"Camera: {camera['name']}\n"
                                + (
                                    ''
                                    if item['object_name'] == 'face'
                                    else f"Confidence: {item['confidence']:.0%}\n"
                                )
                                + f"Time: {timestamp}"
                            )
                            photo = item.get('_snapshot_jpeg')
                            last_capture_at = last_telegram_capture_at.get(event_key)
                            if (
                                last_capture_at is not None
                                and now - last_capture_at
                                < EVENT_COOLDOWN_SECONDS
                            ):
                                continue
                            if photo:
                                if telegram_notifier.enabled:
                                    telegram_photo_queue.put_photo_nowait(
                                        photo, caption
                                    )
                                last_telegram_capture_at[event_key] = now
                                if not event_captured:
                                    await notify_detection_captured()
                            else:
                                logger.warning(
                                    'No detection photo was available for '
                                    'camera %s, zone %s, object %s.',
                                    camera['id'],
                                    zone['id'],
                                    item['object_name'],
                                )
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
