import asyncio
import base64
from datetime import datetime
import logging
from pathlib import Path
import time

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router as api_router
from camera.manager import CameraManager
from config.settings import API_HOST, API_PORT
from database.db import init_db
from detection.processor import DetectionProcessor
from events.store import EventStore
from notifications.telegram import TelegramNotifier
from tracking.byte_tracker import ByteTrackAdapter
from zones.geometry import detection_is_in_zone
from zones.manager import ZoneManager

load_dotenv(Path(__file__).resolve().parent / '.env')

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
last_telegram_at = {}
logger = logging.getLogger(__name__)


@app.on_event('startup')
async def startup_event():
    init_db()
    asyncio.create_task(background_detection_loop())


async def background_detection_loop():
    while True:
        try:
            cameras = camera_manager.list_cameras()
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
                )
                tracked = tracker.update(detections)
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
                    'frame': base64.b64encode(frame).decode('ascii') if frame else None,
                }
                for ws in tuple(connected_clients['monitoring']):
                    try:
                        await ws.send_json(frame_payload)
                    except Exception:
                        connected_clients['monitoring'].discard(ws)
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
                        if now - last_event_at.get(event_key, 0) < 2:
                            continue
                        last_event_at[event_key] = now
                        timestamp = datetime.utcnow().isoformat()
                        if create_event:
                            payload = {
                                'camera_id': camera['id'],
                                'zone_id': zone['id'] if zone else None,
                                'camera_name': camera['name'],
                                'object_name': item['object_name'],
                                'tracking_id': item.get('track_id', item['tracking_id']),
                                'confidence': item.get('confidence') or 0.0,
                                'event_type': 'ENTER',
                                'timestamp': timestamp,
                                'snapshot_path': '',
                            }
                            event_store.add_event(payload)
                            for ws in tuple(connected_clients['events']):
                                try:
                                    await ws.send_json(payload)
                                except Exception:
                                    connected_clients['events'].discard(ws)

                        if send_telegram:
                            telegram_event_key = (
                                camera['id'],
                                zone['id'],
                                item['object_name'],
                            )
                            if now - last_telegram_at.get(
                                telegram_event_key,
                                0,
                            ) < 30:
                                continue
                            last_telegram_at[telegram_event_key] = now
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
                            await asyncio.to_thread(
                                telegram_notifier.send_photo,
                                item.get('_snapshot_jpeg'),
                                caption,
                            )
        except Exception:
            logger.exception('Detection loop iteration failed')
        await asyncio.sleep(0.1)


@app.on_event('shutdown')
def shutdown_event():
    processor.close()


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
