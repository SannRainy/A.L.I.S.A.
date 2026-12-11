"""
A.L.I.S.A. Local AI Server (Windows)
====================================
Menjalankan seluruh workload AI inference secara lokal di komputer Windows:
  - Qwen3-4B (GGUF via llama.cpp, CPU/GPU)
  - STT: Kotoba-Whisper v1.0 (faster-whisper, CPU/GPU)
  - TTS: Style-Bert-VITS2 — diproxy ke server SBV2 lokal (default 127.0.0.1:5050)
  - Keywords: KeyBERT (opsional, fallback regex)

API contract identik dengan modal/app.py sehingga backend Render
cukup mengarahkan LOCAL_AI_URL ke URL Cloudflare Tunnel server ini.

Environment variables:
  LOCAL_AI_API_KEY   Bearer token (wajib diset juga di backend Render)
  LOCAL_AI_PORT      Port uvicorn (default 8100)
  QWEN_GGUF_PATH     Path ke file .gguf Qwen
  WHISPER_MODEL_PATH Path/HF repo model faster-whisper
  SBV2_URL           URL server Style-Bert-VITS2 (default http://127.0.0.1:5050)
  QWEN_N_GPU_LAYERS  Jumlah layer GPU untuk llama.cpp (default -1 = semua)
  ALISA_BACKEND_URL  URL backend Render untuk heartbeat (opsional)
  HEARTBEAT_INTERVAL Detik antar heartbeat (default 60)
"""

import os
import io
import json
import time
import asyncio
import tempfile
import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, Header, UploadFile, File, Form, HTTPException, Request
from fastapi.responses import StreamingResponse, Response
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("local-ai-server")

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent

LOCAL_AI_API_KEY = os.environ.get("LOCAL_AI_API_KEY", "").strip()
LOCAL_AI_PORT = int(os.environ.get("LOCAL_AI_PORT", "8100"))
QWEN_GGUF_PATH = os.environ.get(
    "QWEN_GGUF_PATH",
    str(REPO_ROOT / "backend" / "models" / "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"),
)
WHISPER_MODEL_PATH = os.environ.get(
    "WHISPER_MODEL_PATH",
    str(REPO_ROOT / "backend" / "models" / "kotoba-whisper-v1.0-faster"),
)
SBV2_URL = os.environ.get("SBV2_URL", "http://127.0.0.1:5050").rstrip("/")
QWEN_N_GPU_LAYERS = int(os.environ.get("QWEN_N_GPU_LAYERS", "-1"))
ALISA_BACKEND_URL = os.environ.get("ALISA_BACKEND_URL", "").strip().rstrip("/")
HEARTBEAT_INTERVAL = int(os.environ.get("HEARTBEAT_INTERVAL", "60"))

_STARTED_AT = time.time()

# Model handles (di-load saat startup di thread terpisah)
_llm = None
_whisper = None
_kw_model = None
_load_errors: dict[str, str] = {}
_llm_lock = threading.Lock()
_whisper_lock = threading.Lock()

# Cache health SBV2 (endpoint /status SBV2 lambat ~1 detik)
_sbv2_cache: dict = {"ts": 0.0, "reachable": False}
_SBV2_CACHE_TTL = 10.0


def _verify_auth(authorization: Optional[str]):
    """Bearer auth — fail-closed jika LOCAL_AI_API_KEY dikonfigurasi."""
    if not LOCAL_AI_API_KEY:
        logger.warning("LOCAL_AI_API_KEY kosong — endpoint tidak terproteksi. Set env var ini!")
        return
    if not authorization or authorization != f"Bearer {LOCAL_AI_API_KEY}":
        raise HTTPException(status_code=401, detail="Unauthorized")


def _load_llm():
    global _llm
    if _llm is not None:
        return _llm
    try:
        from llama_cpp import Llama
    except ImportError:
        _load_errors["qwen"] = "llama-cpp-python tidak terinstal"
        return None
    if not os.path.exists(QWEN_GGUF_PATH):
        _load_errors["qwen"] = f"GGUF tidak ditemukan: {QWEN_GGUF_PATH}"
        logger.error(_load_errors["qwen"])
        return None
    for n_gpu in {QWEN_N_GPU_LAYERS, 0}:
        try:
            _llm = Llama(
                model_path=QWEN_GGUF_PATH,
                n_gpu_layers=n_gpu,
                n_ctx=4096,
                n_batch=512,
                verbose=False,
            )
            logger.info(f"[Qwen] LLM loaded: {QWEN_GGUF_PATH} (n_gpu_layers={n_gpu})")
            return _llm
        except Exception as e:
            logger.warning(f"[Qwen] Load gagal dengan n_gpu_layers={n_gpu}: {e}")
            _llm = None
    _load_errors["qwen"] = "Gagal load model GGUF"
    return None


def _load_whisper():
    global _whisper
    if _whisper is not None:
        return _whisper
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        _load_errors["whisper"] = "faster-whisper tidak terinstal"
        return None

    src = WHISPER_MODEL_PATH if os.path.isdir(WHISPER_MODEL_PATH) else WHISPER_MODEL_PATH
    for device, ctype in (("cuda", "float16"), ("cpu", "int8")):
        try:
            _whisper = WhisperModel(src, device=device, compute_type=ctype)
            logger.info(f"[Whisper] Loaded: {src} on {device}/{ctype}")
            return _whisper
        except Exception as e:
            logger.warning(f"[Whisper] Load gagal device={device}: {e}")
            _whisper = None
    _load_errors["whisper"] = "Gagal load model Whisper"
    return None


def _load_kw():
    global _kw_model
    if _kw_model is not None:
        return _kw_model
    try:
        from keybert import KeyBERT
        from sentence_transformers import SentenceTransformer
        _kw_model = KeyBERT(model=SentenceTransformer("paraphrase-MiniLM-L3-v2", device="cpu"))
        logger.info("[KeyBERT] Loaded.")
    except Exception as e:
        _load_errors["keybert"] = str(e)
        logger.warning(f"[KeyBERT] Tidak tersedia ({e}) — fallback regex.")
        _kw_model = False  # sentinel: sudah dicoba, tidak tersedia
    return _kw_model


def _sbv2_reachable() -> bool:
    now = time.time()
    if now - _sbv2_cache["ts"] < _SBV2_CACHE_TTL:
        return _sbv2_cache["reachable"]
    try:
        r = httpx.get(f"{SBV2_URL}/status", timeout=4.0)
        _sbv2_cache["reachable"] = r.status_code == 200
    except Exception:
        _sbv2_cache["reachable"] = False
    _sbv2_cache["ts"] = now
    return _sbv2_cache["reachable"]


def _services_summary() -> dict:
    return {
        "qwen": {"loaded": _llm is not None},
        "whisper": {"loaded": _whisper is not None},
        "sbv2": {"reachable": _sbv2_reachable()},
        "keybert": {"loaded": bool(_kw_model)},
    }


async def _heartbeat_loop():
    if not ALISA_BACKEND_URL:
        return
    url = f"{ALISA_BACKEND_URL}/api/v1/ai/heartbeat"
    headers = {"Authorization": f"Bearer {LOCAL_AI_API_KEY}"} if LOCAL_AI_API_KEY else {}
    # Kirim segera saat startup, lalu periodik
    while True:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(url, json={
                    "hostname": os.environ.get("COMPUTERNAME") or __import__("platform").node(),
                    "services": _services_summary(),
                }, headers=headers)
        except Exception as e:
            logger.debug(f"[Heartbeat] Gagal kirim ke {url}: {e}")
        await asyncio.sleep(HEARTBEAT_INTERVAL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("=== A.L.I.S.A. Local AI Server starting ===")
    logger.info(f"QWEN_GGUF_PATH={QWEN_GGUF_PATH}")
    logger.info(f"WHISPER_MODEL_PATH={WHISPER_MODEL_PATH}")
    logger.info(f"SBV2_URL={SBV2_URL}")

    # Load model-model berat di thread terpisah agar tidak block event loop
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(None, _load_llm)
    await loop.run_in_executor(None, _load_whisper)
    await loop.run_in_executor(None, _load_kw)

    heartbeat_task = asyncio.create_task(_heartbeat_loop())
    yield
    heartbeat_task.cancel()
    logger.info("=== Local AI Server shutdown ===")


app = FastAPI(title="A.L.I.S.A. Local AI Server", lifespan=lifespan)


class ChatRequest(BaseModel):
    messages: list[dict]
    max_tokens: int = 1024
    temperature: float = 0.4
    top_p: float = 0.85
    top_k: int = 30
    repeat_penalty: float = 1.3
    stream: bool = False


class KeywordRequest(BaseModel):
    text: str
    top_n: int = 5


class TTSRequest(BaseModel):
    text: str
    model_id: int = 0
    speaker_id: int = 0
    sdp_ratio: float = 0.4
    noise: float = 0.6
    noisew: float = 0.9
    length: float = 1.1
    language: str = "JP"
    auto_split: str | bool = True
    split_interval: float = 0.5
    style: str = "Neutral"
    style_weight: float = 0.5


@app.get("/health")
async def health(authorization: Optional[str] = Header(default=None)):
    _verify_auth(authorization)
    return {
        "status": "ok",
        "uptime_s": round(time.time() - _STARTED_AT, 1),
        "qwen": {
            "loaded": _llm is not None,
            "model": os.path.basename(QWEN_GGUF_PATH),
            "error": _load_errors.get("qwen"),
        },
        "whisper": {
            "loaded": _whisper is not None,
            "model": os.path.basename(WHISPER_MODEL_PATH),
            "error": _load_errors.get("whisper"),
        },
        "sbv2": {
            "reachable": _sbv2_reachable(),
            "url": SBV2_URL,
        },
        "keybert": {
            "loaded": bool(_kw_model),
            "error": _load_errors.get("keybert"),
        },
    }


@app.post("/v1/chat/completions")
async def chat_completions(req: ChatRequest, authorization: Optional[str] = Header(default=None)):
    _verify_auth(authorization)
    if _llm is None:
        raise HTTPException(status_code=503, detail="Qwen LLM belum siap dimuat")

    kwargs = dict(
        messages=req.messages,
        max_tokens=req.max_tokens,
        temperature=req.temperature,
        top_p=req.top_p,
        top_k=req.top_k,
        repeat_penalty=req.repeat_penalty,
        stop=["<|im_end|>", "<|eot_id|>"],
    )

    if req.stream:
        def event_stream():
            stream = _llm.create_chat_completion(**kwargs, stream=True)
            for chunk in stream:
                delta = chunk["choices"][0].get("delta", {}).get("content", "")
                if delta:
                    yield f"data: {json.dumps({'content': delta})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    loop = asyncio.get_running_loop()
    resp = await loop.run_in_executor(
        None, lambda: _llm.create_chat_completion(**kwargs, stream=False)
    )
    return {"content": resp["choices"][0]["message"]["content"]}


@app.post("/v1/stt")
async def transcribe(
    audio: UploadFile = File(...),
    language: str = Form(default="ja"),
    authorization: Optional[str] = Header(default=None),
):
    _verify_auth(authorization)
    if _whisper is None:
        raise HTTPException(status_code=503, detail="Whisper model belum siap")

    raw = await audio.read()
    suffix = os.path.splitext(audio.filename or "input.webm")[1] or ".webm"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(raw)
        tmp_path = tmp.name

    try:
        def run():
            segments, info = _whisper.transcribe(
                tmp_path,
                language=language,
                beam_size=5,
                initial_prompt="日本語の会話です。ひらがな、カタカナ、漢字。",
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500),
            )
            return list(segments), info

        loop = asyncio.get_running_loop()
        segments_list, info = await loop.run_in_executor(None, run)
        text = "".join(s.text for s in segments_list).strip()
        return {"text": text, "language": info.language}
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


@app.post("/v1/keywords")
async def extract_keywords(req: KeywordRequest, authorization: Optional[str] = Header(default=None)):
    _verify_auth(authorization)
    kw = _load_kw()

    if kw:
        kws = kw.extract_keywords(
            req.text,
            top_n=req.top_n,
            keyphrase_ngram_range=(1, 2),
            stop_words=None,
            use_mmr=True,
            diversity=0.5,
        )
        return {"keywords": [k for k, s in kws if s >= 0.2]}

    # Fallback regex sederhana jika KeyBERT tidak tersedia
    import re
    words = re.findall(r"[A-Za-z][A-Za-z\-']{2,}", req.text)
    seen, out = set(), []
    for w in words:
        lw = w.lower()
        if lw not in seen:
            seen.add(lw)
            out.append(w)
        if len(out) >= req.top_n:
            break
    return {"keywords": out}


@app.post("/v1/tts")
async def synthesize_tts(req: TTSRequest, authorization: Optional[str] = Header(default=None)):
    """Proxy ke Style-Bert-VITS2 server lokal (port 5050)."""
    _verify_auth(authorization)
    if not _sbv2_reachable():
        raise HTTPException(status_code=503, detail="Style-Bert-VITS2 server tidak berjalan")

    auto_split_bool = req.auto_split if isinstance(req.auto_split, bool) else str(req.auto_split).lower() == "true"
    params = {
        "text": req.text,
        "model_id": req.model_id,
        "speaker_id": req.speaker_id,
        "sdp_ratio": req.sdp_ratio,
        "noise": req.noise,
        "noisew": req.noisew,
        "length": req.length,
        "language": req.language,
        "auto_split": "true" if auto_split_bool else "false",
        "split_interval": req.split_interval,
        "style": req.style,
        "style_weight": req.style_weight,
    }

    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            resp = await client.post(f"{SBV2_URL}/voice", params=params)
        if resp.status_code != 200:
            raise HTTPException(status_code=502, detail=f"SBV2 error {resp.status_code}: {resp.text[:200]}")
        return Response(content=resp.content, media_type="audio/wav")
    except httpx.HTTPError as e:
        raise HTTPException(status_code=503, detail=f"Gagal menghubungi SBV2: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=LOCAL_AI_PORT, reload=False)
