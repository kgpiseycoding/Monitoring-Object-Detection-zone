import re
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from fastapi.responses import FileResponse, Response, StreamingResponse

from app_settings import app_settings
from camera.manager import CameraManager
from config.settings import SNAPSHOT_DIR, VIDEO_DIR
from events.store import EventStore
from notifications.telegram import (
    get_telegram_settings,
    update_telegram_settings,
    TelegramNotifier,
)
from zones.manager import ZoneManager

router = APIRouter(prefix='/api')
camera_manager = CameraManager()
zone_manager = ZoneManager()
event_store = EventStore()


class CameraCreate(BaseModel):
    name: str
    source_url: str
    camera_type: str = 'rtsp'


class ZoneCreate(BaseModel):
    camera_id: int
    name: str
    zone_type: str = 'rectangle'
    coordinates: list[float] = Field(default_factory=list)
    color: str = '#4ADE80'
    enabled: bool = True
    selected_categories: list[str] = Field(default_factory=list)
    alert_enabled: bool = True
    telegram_enabled: bool = False


class SettingsUpdate(BaseModel):
    alert_notifications: Optional[bool] = None
    restricted_zone_protection: Optional[bool] = None
    confidence_threshold: Optional[float] = Field(
        default=None,
        ge=0.05,
        le=0.95,
    )
    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    telegram_clear: bool = False


@router.get('/cameras')
def list_cameras():
    return camera_manager.list_cameras()


@router.get('/settings')
def get_settings():
    return {**app_settings.get(), **get_telegram_settings()}


@router.put('/settings')
def update_settings(payload: SettingsUpdate):
    try:
        changes = payload.model_dump(exclude_none=True)
        token = changes.pop('telegram_bot_token', None)
        chat_id = changes.pop('telegram_chat_id', None)
        clear_telegram = changes.pop('telegram_clear', False)
        if clear_telegram and (token is not None or chat_id is not None):
            raise ValueError(
                'Do not provide Telegram values when removing credentials'
            )
        settings = app_settings.update(changes) if changes else app_settings.get()
        if clear_telegram or token is not None or chat_id is not None:
            update_telegram_settings(
                token=token,
                chat_id=chat_id,
                clear=clear_telegram,
            )
        return {**settings, **get_telegram_settings()}
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except OSError as error:
        raise HTTPException(
            status_code=500,
            detail='Could not save Telegram credentials',
        ) from error


@router.post('/telegram/test')
def test_telegram():
    sent, detail = TelegramNotifier().send_test_message()
    if not sent:
        raise HTTPException(status_code=502, detail=detail)
    return {'status': 'ok', 'detail': detail}


@router.post('/cameras')
def create_camera(camera: CameraCreate):
    return camera_manager.create_camera(camera.name, camera.source_url, camera.camera_type)


@router.put('/cameras/{camera_id}')
def update_camera(camera_id: int, payload: dict):
    updated = camera_manager.update_camera(camera_id, payload)
    if updated is None:
        raise HTTPException(status_code=404, detail='Camera not found')
    return updated


@router.delete('/cameras/{camera_id}')
def delete_camera(camera_id: int):
    camera_manager.delete_camera(camera_id)
    return {'status': 'deleted'}


@router.post('/cameras/{camera_id}/connect')
def connect_camera(camera_id: int):
    camera = camera_manager.connect_camera(camera_id)
    if camera is None:
        raise HTTPException(status_code=404, detail='Camera not found')
    return camera


@router.post('/cameras/{camera_id}/disconnect')
def disconnect_camera(camera_id: int):
    camera = camera_manager.disconnect_camera(camera_id)
    if camera is None:
        raise HTTPException(status_code=404, detail='Camera not found')
    return camera


@router.get('/zones')
def list_zones():
    return zone_manager.list_zones()


@router.post('/zones')
def create_zone(zone: ZoneCreate):
    return zone_manager.create_zone(zone.model_dump())

@router.get('/zones/{zone_id}')
def get_zone(zone_id: int):
    zone = zone_manager.get_zone(zone_id)
    if zone is None:
        raise HTTPException(status_code=404, detail='Zone not found')
    return zone


@router.put('/zones/{zone_id}')
def update_zone(zone_id: int, payload: dict):
    updated = zone_manager.update_zone(zone_id, payload)
    if updated is None:
        raise HTTPException(status_code=404, detail='Zone not found')
    return updated


@router.delete('/zones/{zone_id}')
def delete_zone(zone_id: int):
    zone_manager.delete_zone(zone_id)
    return {'status': 'deleted'}


@router.get('/events')
def list_events():
    return event_store.get_events()


@router.get('/events/{event_id}')
def get_event(event_id: int):
    event = event_store.get_event(event_id)
    if event is None:
        raise HTTPException(status_code=404, detail='Event not found')
    return event


@router.get('/events/{event_id}/snapshot')
def get_event_snapshot(event_id: int):
    event = event_store.get_event(event_id)
    if event is None:
        raise HTTPException(status_code=404, detail='Event not found')
    filename = event.get('snapshot_path')
    if not filename:
        raise HTTPException(
            status_code=404,
            detail='No snapshot is available for this event',
        )
    path = (SNAPSHOT_DIR / filename).resolve()
    if path.parent != SNAPSHOT_DIR.resolve() or not path.is_file():
        raise HTTPException(status_code=404, detail='Snapshot not found')
    return FileResponse(path, media_type='image/jpeg')


@router.get('/events/{event_id}/video')
def get_event_video(event_id: int, request: Request):
    event = event_store.get_event(event_id)
    if event is None:
        raise HTTPException(status_code=404, detail='Event not found')
    filename = event.get('video_path')
    if not filename:
        raise HTTPException(
            status_code=404,
            detail='No video clip is available for this event',
        )
    path = (VIDEO_DIR / filename).resolve()
    if path.parent != VIDEO_DIR.resolve() or not path.is_file():
        raise HTTPException(status_code=404, detail='Video clip not found')

    file_size = path.stat().st_size
    start = 0
    end = file_size - 1
    status_code = 200
    headers = {'Accept-Ranges': 'bytes'}
    range_header = request.headers.get('range', '').strip()
    match = re.fullmatch(r'bytes=(\d*)-(\d*)', range_header)
    if match and (match.group(1) or match.group(2)):
        if match.group(1):
            start = int(match.group(1))
            end = int(match.group(2)) if match.group(2) else file_size - 1
            if file_size == 0 or start >= file_size or end < start:
                return Response(
                    status_code=416,
                    headers={
                        'Accept-Ranges': 'bytes',
                        'Content-Range': f'bytes */{file_size}',
                    },
                )
            end = min(end, file_size - 1)
        else:
            suffix_length = int(match.group(2))
            if file_size == 0 or suffix_length == 0:
                return Response(
                    status_code=416,
                    headers={
                        'Accept-Ranges': 'bytes',
                        'Content-Range': f'bytes */{file_size}',
                    },
                )
            start = max(0, file_size - suffix_length)
            end = file_size - 1
        status_code = 206
        headers['Content-Range'] = f'bytes {start}-{end}/{file_size}'

    content_length = max(0, end - start + 1)
    headers['Content-Length'] = str(content_length)
    return StreamingResponse(
        _iter_video_bytes(path, start, content_length),
        status_code=status_code,
        media_type='video/mp4',
        headers=headers,
    )


def _iter_video_bytes(path, start, length):
    with path.open('rb') as video_file:
        video_file.seek(start)
        remaining = length
        while remaining:
            chunk = video_file.read(min(64 * 1024, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


@router.get('/statistics')
def statistics():
    cameras = camera_manager.list_cameras()
    zones = zone_manager.list_zones()
    events = event_store.get_events()
    return {
        'total_cameras': len(cameras),
        'active_cameras': sum(1 for camera in cameras if camera['status'] == 'connected'),
        'disconnected_cameras': sum(1 for camera in cameras if camera['status'] != 'connected'),
        'total_detected_objects': sum(
            1 for item in events if item['event_type'] == 'ENTER'
        ),
        'people_detected': sum(
            1 for item in events
            if item['event_type'] == 'ENTER'
            and item['object_name'] == 'person'
        ),
        'vehicles_detected': sum(
            1 for item in events
            if item['event_type'] == 'ENTER'
            and item['object_name'] in {'car', 'motorcycle', 'truck', 'bus'}
        ),
        'active_zones': sum(1 for zone in zones if zone['enabled']),
        'total_alerts': sum(1 for item in events if item['event_type'] in {'ENTER', 'EXIT'}),
        'todays_events': len(events),
    }


@router.get('/snapshots/{filename}')
def get_snapshot(filename: str):
    from pathlib import Path
    from fastapi.responses import FileResponse

    path = Path('snapshots') / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail='Snapshot not found')
    return FileResponse(path)
