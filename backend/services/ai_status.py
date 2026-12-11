"""
Local-Online AI Status & Heartbeat Service.

Backend Render memantau Local AI Server (Windows lokal via Cloudflare Tunnel):
  - Polling health: GET {LOCAL_AI_URL}/health (di-cache singkat)
  - Heartbeat: POST /api/v1/ai/heartbeat dari local_server (opsional, real-time)

Tidak ada cloud fallback — jika provider "local_online" dan server tidak
terjangkau, seluruh request AI dianggap unavailable.
"""

import time
import logging
import asyncio
from typing import Any

import httpx

from core.config import settings

logger = logging.getLogger(__name__)

_HEALTH_CACHE_TTL = 15.0   # detik — interval health check efektif
_HEALTH_TIMEOUT = 8.0

_cache_lock = asyncio.Lock()
_cached_status: dict | None = None
_cache_ts: float = 0.0

# Heartbeat terakhir yang dilaporkan local_server (epoch detik)
_last_heartbeat: dict | None = None


def is_local_online_mode() -> bool:
    """True jika provider AI aktif adalah Local-Online (Windows via tunnel)."""
    try:
        from services import llm_agent
        return llm_agent._active_provider == "local_online"
    except Exception:
        cfg = (settings.AI_PROVIDER or "auto").strip().lower()
        if cfg == "local_online":
            return True
        return bool((settings.LOCAL_AI_URL or "").strip()) and not (settings.MODAL_API_URL or "").strip()


def _local_ai_url() -> str:
    return (settings.LOCAL_AI_URL or "").strip().rstrip("/")


def _auth_headers() -> dict[str, str]:
    key = (settings.LOCAL_AI_API_KEY or "").strip()
    return {"Authorization": f"Bearer {key}"} if key else {}


async def _fetch_local_health() -> dict[str, Any]:
    """Panggil GET {LOCAL_AI_URL}/health. Return dict mentah atau {'error': ...}."""
    base = _local_ai_url()
    if not base:
        return {"error": "LOCAL_AI_URL belum dikonfigurasi"}
    try:
        async with httpx.AsyncClient(timeout=_HEALTH_TIMEOUT) as client:
            resp = await client.get(f"{base}/health", headers=_auth_headers())
        if resp.status_code == 200:
            data = resp.json()
            data["_reachable"] = True
            return data
        return {"error": f"HTTP {resp.status_code}", "_reachable": False}
    except Exception as e:
        return {"error": str(e), "_reachable": False}


def _normalize(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalisasi response /health local_server menjadi status per-model."""
    if not raw.get("_reachable"):
        return {
            "local_agent": "offline",
            "qwen": {"status": "offline"},
            "sbv2": {"status": "unknown"},
            "whisper": {"status": "unknown"},
            "ai_available": False,
            "error": raw.get("error", "Local AI Server tidak terjangkau"),
        }

    qwen = raw.get("qwen") or {}
    whisper = raw.get("whisper") or {}
    sbv2 = raw.get("sbv2") or {}

    qwen_ok = bool(qwen.get("loaded", qwen.get("ready", False)))
    whisper_ok = bool(whisper.get("loaded", whisper.get("ready", False)))
    sbv2_ok = bool(sbv2.get("reachable", sbv2.get("ready", False)))

    return {
        "local_agent": "online",
        "qwen": {
            "status": "ready" if qwen_ok else "loading",
            "model": qwen.get("model"),
            "device": qwen.get("device"),
        },
        "sbv2": {
            "status": "ready" if sbv2_ok else "offline",
            "url": sbv2.get("url"),
        },
        "whisper": {
            "status": "ready" if whisper_ok else "loading",
            "model": whisper.get("model"),
            "device": whisper.get("device"),
        },
        "keybert": bool((raw.get("keybert") or {}).get("loaded", raw.get("keybert_loaded", False))),
        "ai_available": qwen_ok and whisper_ok and sbv2_ok,
        "uptime_s": raw.get("uptime_s"),
    }


async def get_ai_status(force: bool = False) -> dict[str, Any]:
    """Status AI untuk dashboard. Di-cache selama _HEALTH_CACHE_TTL detik."""
    global _cached_status, _cache_ts

    now = time.monotonic()
    async with _cache_lock:
        if not force and _cached_status is not None and (now - _cache_ts) < _HEALTH_CACHE_TTL:
            result = dict(_cached_status)
        else:
            raw = await _fetch_local_health()
            result = _normalize(raw)
            result["checked_at"] = time.time()
            _cached_status = result
            _cache_ts = now

    result = dict(result)
    result["provider"] = "local_online" if is_local_online_mode() else (
        "modal" if (settings.MODAL_API_URL or "").strip() else "local"
    )
    result["local_ai_url"] = _local_ai_url() or None
    if _last_heartbeat:
        result["last_heartbeat"] = _last_heartbeat
    return result


async def is_ai_available() -> bool:
    """True jika provider bukan local_online, atau Local AI Server sehat & semua model ready."""
    if not is_local_online_mode():
        return True
    status = await get_ai_status()
    return bool(status.get("ai_available"))


def record_heartbeat(payload: dict[str, Any]) -> None:
    """Dipanggil endpoint /ai/heartbeat — simpan timestamp + ringkasan services."""
    global _last_heartbeat
    _last_heartbeat = {
        "received_at": time.time(),
        "services": payload.get("services") or payload,
        "hostname": payload.get("hostname"),
    }
    logger.info(f"[AI Heartbeat] diterima dari local_server: {_last_heartbeat['services']}")
