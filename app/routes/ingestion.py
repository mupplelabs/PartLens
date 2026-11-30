import asyncio
import json
import time
from typing import Optional, Set
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.config import (
    IngestionSettingsUpdate,
    load_ingestion_config,
    save_ingestion_config
)

router = APIRouter(prefix="/api/ingestion", tags=["ingestion"])

# State tracking for the ingestion sidecar container
_last_heartbeat: Optional[dict] = None
_last_heartbeat_time: float = 0.0
_event_listeners: Set[asyncio.Queue] = set()

class IngestionHeartbeatRequest(BaseModel):
    service_id: str = "partlens-ingestion"
    status: str = "idle"  # idle | processing | waiting
    pending_files: int = 0
    last_batch_time: Optional[float] = None
    processed_count_session: int = 0
    failed_count_session: int = 0

class IngestionNotifyRequest(BaseModel):
    batch_size: int = 0
    sample_ids: list[str] = []
    timestamp: Optional[float] = None

def is_ingestion_online() -> bool:
    global _last_heartbeat_time
    return (time.time() - _last_heartbeat_time) < 60.0

def get_ingestion_state() -> dict:
    online = is_ingestion_online()
    return {
        "online": online,
        "last_heartbeat": _last_heartbeat,
        "last_heartbeat_seconds_ago": round(time.time() - _last_heartbeat_time, 1) if _last_heartbeat_time > 0 else None,
        "config": load_ingestion_config()
    }

async def broadcast_event(event_type: str, data: dict):
    """Broadcast an SSE event to all connected UI clients."""
    if not _event_listeners:
        return
    dead_queues = set()
    for q in list(_event_listeners):
        try:
            q.put_nowait({"event": event_type, "data": data})
        except Exception:
            dead_queues.add(q)
    for dq in dead_queues:
        _event_listeners.discard(dq)

@router.post("/heartbeat")
async def receive_heartbeat(req: IngestionHeartbeatRequest):
    """
    Heartbeat endpoint invoked by the ingestion sidecar service every 15-30s.
    Returns status and the current server-stored ingestion configuration.
    """
    global _last_heartbeat, _last_heartbeat_time
    was_offline = not is_ingestion_online()
    _last_heartbeat = req.model_dump()
    _last_heartbeat_time = time.time()

    current_config = load_ingestion_config()

    # If the service just came online, notify UI clients
    if was_offline:
        asyncio.create_task(broadcast_event("ingestion_status", get_ingestion_state()))

    return {
        "status": "ok",
        "server_time": time.time(),
        "config": current_config
    }

@router.get("/status")
async def get_status():
    """Returns the current online status and configuration of the ingestion service."""
    return get_ingestion_state()

@router.post("/notify")
async def receive_notify(req: IngestionNotifyRequest):
    """
    Invoked by the ingestion sidecar when a batch has finished processing.
    Broadcasts a 'batch_completed' event to all connected web clients via SSE.
    """
    event_data = {
        "batch_size": req.batch_size,
        "sample_ids": req.sample_ids,
        "timestamp": req.timestamp or time.time()
    }
    await broadcast_event("batch_completed", event_data)
    return {"status": "ok", "broadcasted": len(_event_listeners)}

@router.get("/events/stream")
async def stream_events(request: Request):
    """
    Server-Sent Events (SSE) stream for real-time UI updates
    (batch completion, sidecar status changes, configuration sync).
    """
    queue: asyncio.Queue = asyncio.Queue(maxsize=100)
    _event_listeners.add(queue)

    async def event_generator():
        try:
            # 1. Send initial status event on connect
            init_data = json.dumps(get_ingestion_state())
            yield f"event: ingestion_status\ndata: {init_data}\n\n"

            # 2. Event loop with 15-second keepalive pings
            while True:
                # Check for client disconnect
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    evt_name = msg.get("event", "message")
                    evt_data = json.dumps(msg.get("data", {}))
                    yield f"event: {evt_name}\ndata: {evt_data}\n\n"
                except asyncio.TimeoutError:
                    # SSE comment keepalive to prevent proxy / browser timeout
                    yield ": keepalive\n\n"
        finally:
            _event_listeners.discard(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )

# Settings endpoints under /api/settings/ingestion
settings_router = APIRouter(prefix="/api/settings/ingestion", tags=["settings"])

@settings_router.get("")
async def get_ingestion_settings():
    return load_ingestion_config()

@settings_router.post("")
async def update_ingestion_settings(update: IngestionSettingsUpdate):
    try:
        new_config = save_ingestion_config(update.model_dump(exclude_unset=True))
        # Broadcast config change via SSE so clients and sidecar can react
        asyncio.create_task(broadcast_event("config_updated", new_config))
        return {
            "success": True,
            "config": new_config
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
