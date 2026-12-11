"""
Endpoint status & heartbeat untuk arsitektur Local-Online AI.

- GET  /api/v1/ai/status    -> status Qwen, SBV2, Whisper, Local Agent (untuk dashboard)
- POST /api/v1/ai/heartbeat -> dikirim periodic oleh local_server (Windows) via tunnel
"""

import logging
from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from core.config import settings
from services import ai_status

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai", tags=["ai-status"])


class HeartbeatRequest(BaseModel):
    hostname: str | None = None
    services: dict[str, Any] | None = None
    # Terima payload bebas sebagai fallback
    model_config = {"extra": "allow"}


@router.get("/status")
async def ai_status_endpoint(force: bool = False):
    """Status realtime Local AI Server (di-cache ~15 detik di backend)."""
    return await ai_status.get_ai_status(force=force)


@router.post("/heartbeat")
async def ai_heartbeat(request: HeartbeatRequest, authorization: str | None = Header(default=None)):
    """Heartbeat dari local_server — update last_seen tanpa polling."""
    expected = (settings.LOCAL_AI_API_KEY or "").strip()
    if expected and authorization != f"Bearer {expected}":
        raise HTTPException(status_code=401, detail="Unauthorized heartbeat")
    payload = request.model_dump(exclude_none=True)
    ai_status.record_heartbeat(payload)
    return {"status": "ok", "received_at": payload.get("received_at") or payload}
