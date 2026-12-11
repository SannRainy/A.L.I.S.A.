import os
os.environ.pop("HF_HUB_OFFLINE", None)
os.environ.pop("TRANSFORMERS_OFFLINE", None)
os.environ.pop("HF_DATASETS_OFFLINE", None)


import json
import asyncio
import logging
import re
import base64
from functools import lru_cache
from typing import AsyncGenerator, Any
import httpx

try:
    from llama_cpp import Llama
except ImportError:
    Llama = None  # type: ignore

from core.config import settings
from services.voice_service import VoiceService
from services.supabase_service import SupabaseService
from logic.db_orchestrator import DBOrchestrator
from services.romaji_utils import generate_romaji_hybrid

logger = logging.getLogger(__name__)

# Local (Llama.cpp) state
_llama_model: Any = None
_active_model_path: str = settings.UNSLOTH_MODEL_PATH
_model_lock = asyncio.Lock()
_init_lock = asyncio.Lock()

# Cloud / Remote state — provider: "local" | "hf_cloud" | "modal" | "local_online"
def _resolve_initial_provider() -> str:
    cfg = (settings.AI_PROVIDER or "auto").strip().lower()
    if cfg in ("modal", "hf_cloud", "local", "local_online"):
        return cfg
    if (settings.LOCAL_AI_URL or "").strip():
        return "local_online"
    if (settings.MODAL_API_URL or "").strip():
        return "modal"
    if Llama is None and (settings.HF_TOKEN or "").strip():
        return "hf_cloud"
    return "local"

_active_provider: str = _resolve_initial_provider()
_hf_token: str = settings.HF_TOKEN
_hf_model_repo: str = settings.HF_MODEL_REPO

HF_CLOUD_MODEL_ID = "hf_cloud:" + settings.HF_MODEL_REPO  # sentinel ID utk UI

_MODAL_MAX_RETRIES = 3
_MODAL_BACKOFF_BASE = 2.0
_RETRYABLE_STATUS = {502, 503, 504}


def _remote_base_url() -> str:
    """Base URL remote AI endpoint sesuai provider aktif (Modal atau Local-Online via Cloudflare Tunnel)."""
    if _active_provider == "local_online":
        return (settings.LOCAL_AI_URL or "").strip().rstrip("/")
    return (settings.MODAL_API_URL or "").strip().rstrip("/")


def _remote_api_key() -> str:
    if _active_provider == "local_online":
        return (settings.LOCAL_AI_API_KEY or "").strip()
    return (settings.MODAL_API_KEY or "").strip()


def _modal_headers() -> dict[str, str]:
    headers: dict[str, str] = {}
    key = _remote_api_key()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _is_remote_provider() -> bool:
    return _active_provider in ("modal", "local_online")


async def _call_modal_chat(messages: list[dict], max_tokens: int = 150, temperature: float = 0.1) -> str:
    base_url = _remote_base_url()
    if not base_url:
        raise RuntimeError("Endpoint AI remote belum dikonfigurasi (LOCAL_AI_URL / MODAL_API_URL).")
    headers = _modal_headers()
    payload = {
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False,
    }
    last_err: Exception | None = None
    for attempt in range(1, _MODAL_MAX_RETRIES + 1):
        try:
            async with httpx.AsyncClient(timeout=180.0) as client:
                resp = await client.post(f"{base_url}/v1/chat/completions", json=payload, headers=headers)
            if resp.status_code in _RETRYABLE_STATUS and attempt < _MODAL_MAX_RETRIES:
                delay = _MODAL_BACKOFF_BASE ** attempt
                logger.warning(f"[Modal LLM] Status {resp.status_code} (cold start?), retry {attempt}/{_MODAL_MAX_RETRIES} dalam {delay}s...")
                await asyncio.sleep(delay)
                continue
            resp.raise_for_status()
            return resp.json().get("content", "")
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RemoteProtocolError) as e:
            last_err = e
            if attempt < _MODAL_MAX_RETRIES:
                delay = _MODAL_BACKOFF_BASE ** attempt
                logger.warning(f"[Modal LLM] {type(e).__name__}, retry {attempt}/{_MODAL_MAX_RETRIES} dalam {delay}s...")
                await asyncio.sleep(delay)
                continue
            raise
    raise last_err or RuntimeError("Modal LLM request failed")


async def _stream_modal_chat(messages: list[dict], max_tokens: int = 2048, temperature: float = 0.4) -> AsyncGenerator[str, None]:
    base_url = _remote_base_url()
    if not base_url:
        raise RuntimeError("Endpoint AI remote belum dikonfigurasi (LOCAL_AI_URL / MODAL_API_URL).")
    headers = _modal_headers()
    payload = {
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": 0.85,
        "top_k": 30,
        "repeat_penalty": 1.3,
        "stream": True,
    }
    for attempt in range(1, _MODAL_MAX_RETRIES + 1):
        yielded_any = False
        try:
            async with httpx.AsyncClient(timeout=180.0) as client:
                async with client.stream("POST", f"{base_url}/v1/chat/completions", json=payload, headers=headers) as resp:
                    if resp.status_code in _RETRYABLE_STATUS and attempt < _MODAL_MAX_RETRIES:
                        delay = _MODAL_BACKOFF_BASE ** attempt
                        logger.warning(f"[Modal Stream] Status {resp.status_code} (cold start?), retry {attempt}/{_MODAL_MAX_RETRIES} dalam {delay}s...")
                        await asyncio.sleep(delay)
                        continue
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        data_str = line[6:].strip()
                        if data_str == "[DONE]":
                            return
                        try:
                            chunk = json.loads(data_str)
                            content = chunk.get("content", "")
                            if content:
                                yielded_any = True
                                yield content
                        except json.JSONDecodeError:
                            continue
                    return
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RemoteProtocolError) as e:
            if not yielded_any and attempt < _MODAL_MAX_RETRIES:
                delay = _MODAL_BACKOFF_BASE ** attempt
                logger.warning(f"[Modal Stream] {type(e).__name__}, retry {attempt}/{_MODAL_MAX_RETRIES} dalam {delay}s...")
                await asyncio.sleep(delay)
                continue
            raise

async def get_active_model_path() -> str:
    global _active_model_path, _active_provider, _hf_model_repo
    if _active_provider == "modal":
        return "modal:" + (settings.MODAL_API_URL or "unconfigured")
    if _active_provider == "local_online":
        return "local_online:" + (settings.LOCAL_AI_URL or "unconfigured")
    if _active_provider == "hf_cloud":
        return "hf_cloud:" + _hf_model_repo
    return _active_model_path

async def get_llama_model_async():
    global _llama_model, _active_model_path
    if Llama is None:
        raise RuntimeError("llama_cpp tidak terinstal di environment ini (gunakan MODAL_API_URL atau hf_cloud).")
    if _llama_model is None:
        async with _init_lock:
            if _llama_model is None:
                logger.info(f"Memuat model dari {_active_model_path}...")
                _llama_model = await asyncio.to_thread(
                    Llama,
                    model_path   = _active_model_path,
                    n_gpu_layers = 10,
                    n_ctx        = 2048,
                    n_batch      = 512,
                    verbose      = False,
                )
                logger.info(f"Model Llama.cpp dimuat dari {_active_model_path}.")
    return _llama_model

async def switch_model_async(model_filename: str) -> None:
    """Ganti model aktif. Jika model_filename == HF_CLOUD_MODEL_ID atau starts dengan hf_cloud:, switch ke HF Cloud."""
    global _llama_model, _active_model_path, _active_provider, _hf_model_repo

    if model_filename == HF_CLOUD_MODEL_ID or model_filename.startswith("hf_cloud:"):
        async with _init_lock:
            async with _model_lock:
                if _llama_model is not None:
                    logger.info("Unloading local model sebelum beralih ke HF Cloud...")
                    try:
                        if hasattr(_llama_model, "close"):
                            _llama_model.close()
                    except Exception as e:
                        logger.warning(f"Gagal menutup model: {e}")
                    del _llama_model
                    _llama_model = None
                    import gc; gc.collect()

                if model_filename.startswith("hf_cloud:"):
                    target_repo = model_filename.split("hf_cloud:", 1)[1]
                    if target_repo:
                        _hf_model_repo = target_repo

                _active_provider = "hf_cloud"
                logger.info(f"Provider beralih ke HF Cloud: {_hf_model_repo}")
        return

    # Switch ke model lokal (.gguf)
    base_name = os.path.basename(model_filename)
    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidate_path = os.path.join(backend_dir, "models", base_name)

    if not os.path.exists(candidate_path):
        candidate_path = os.path.join("models", base_name)
        if not os.path.exists(candidate_path):
            if not base_name.endswith(".gguf"):
                base_name_gguf = base_name + ".gguf"
                candidate_path = os.path.join(backend_dir, "models", base_name_gguf)
                if not os.path.exists(candidate_path):
                    candidate_path = os.path.join("models", base_name_gguf)
                    if not os.path.exists(candidate_path):
                        raise FileNotFoundError(f"Model file {base_name} atau {base_name_gguf} tidak ditemukan di folder models/.")
            else:
                raise FileNotFoundError(f"Model file {base_name} tidak ditemukan di folder models/.")

    logger.info(f"Mengalihkan model ke: {candidate_path}")

    async with _init_lock:
        async with _model_lock:
            if _llama_model is not None:
                logger.info("Menonaktifkan dan mengeluarkan (unloading) model aktif saat ini...")
                try:
                    if hasattr(_llama_model, "close"):
                        _llama_model.close()
                except Exception as e:
                    logger.warning(f"Gagal menutup model: {e}")
                del _llama_model
                _llama_model = None

                import gc
                gc.collect()
                logger.info("Model sebelumnya berhasil dilepas dari memori.")

            _active_provider = "local"
            _active_model_path = candidate_path
            logger.info(f"Memuat model baru ke memori: {_active_model_path}...")

            _llama_model = await asyncio.to_thread(
                Llama,
                model_path   = _active_model_path,
                n_gpu_layers = 10,
                n_ctx        = 2048,
                n_batch      = 512,
                verbose      = False,
            )
            logger.info("Model baru berhasil dimuat.")


async def test_hf_cloud_connection() -> dict:
    """
    Test koneksi ke HuggingFace Inference API.
    Returns dict: {ok: bool, latency_ms: int, model: str, error: str|None}
    """
    import time
    try:
        from huggingface_hub import InferenceClient
        import huggingface_hub.constants
        huggingface_hub.constants.HF_HUB_OFFLINE = False
    except ImportError:
        return {"ok": False, "latency_ms": 0, "model": _hf_model_repo,
                "error": "huggingface_hub tidak ter-install. Jalankan: pip install huggingface_hub"}

    try:
        t0 = time.monotonic()
        client = InferenceClient(model=_hf_model_repo, token=_hf_token)
        response = await asyncio.to_thread(
            client.chat_completion,
            messages=[{"role": "user", "content": "Hi"}],
            max_tokens=5,
            stream=False,
        )
        latency_ms = int((time.monotonic() - t0) * 1000)
        reply = response.choices[0].message.content if response.choices else ""
        return {"ok": True, "latency_ms": latency_ms, "model": _hf_model_repo,
                "reply_sample": reply, "error": None}
    except Exception as e:
        return {"ok": False, "latency_ms": 0, "model": _hf_model_repo, "error": str(e)}


async def _stream_hf_cloud(messages: list[dict], max_tokens: int = 512, mode: str = "discovery") -> AsyncGenerator[str, None]:
    """
    Stream response dari HuggingFace Inference API (text-generation via InferenceClient).
    Yield token-token sebagai string secara streaming (low latency).
    Mode 'voice'/'speaking' menggunakan temperature lebih rendah untuk kepatuhan format.
    """
    try:
        from huggingface_hub import InferenceClient
        import huggingface_hub.constants
        huggingface_hub.constants.HF_HUB_OFFLINE = False
    except ImportError:
        yield "[ERROR] huggingface_hub tidak ter-install."
        return

    if mode in ("voice", "speaking"):
        temperature = 0.3
        top_p = 0.85
    else:
        temperature = 0.5
        top_p = 0.9

    try:
        client = InferenceClient(model=_hf_model_repo, token=_hf_token)

        extra_body = None
        if "qwen3" in _hf_model_repo.lower():
            extra_body = {"chat_template_kwargs": {"enable_thinking": False}}

        def get_stream():
            kwargs = {
                "messages": messages,
                "max_tokens": max_tokens,
                "stream": True,
                "temperature": temperature,
            }
            if extra_body:
                kwargs["extra_body"] = extra_body
            return client.chat_completion(**kwargs)

        stream = await asyncio.to_thread(get_stream)
        loop = asyncio.get_running_loop()

        def _next():
            try:
                return next(stream)
            except StopIteration:
                return None

        while True:
            chunk = await loop.run_in_executor(None, _next)
            if chunk is None:
                break
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta.content or ""
            if delta:
                yield delta

    except Exception as e:
        logger.error(f"HF Cloud stream error: {e}")
        yield f"[ERROR] {e}"



_JP_RE      = re.compile(r"[\u3000-\u9FFF\uFF00-\uFFEF]+")
_JP_PUNCT_RE = re.compile(r'[\u3002\u3001\uff01\uff1f\u300c\u300d\u300e\u300f\u3010\u3011\u3014\u3015\u30fb\u2026\u30fb,.!?\s]')
_NUMBER_RE  = re.compile(r"\b(\d+)\b")
_WORD_RE    = re.compile(r"[^\s\-「」。、？！,.!?\"'()「」【】（）]+")
_PHRASE_END = re.compile(r'([,.!?。！？、]|\n)\s*$')
_DATA_BLOCK = re.compile(r'\|\|\|DATA(.*?)DATA\|\|\|', re.DOTALL)

_LISTING_PATTERNS = [
    (re.compile(r"(sebutkan|berikan|kasih|tampilkan|list|tunjukkan|minta|ajari|ajarkan|jelaskan|mau|ingin).{0,30}(kanji|huruf|karakter|漢字)", re.I), "list_kanji"),
    (re.compile(r"(sebutkan|berikan|kasih|tampilkan|list|tunjukkan|minta|ajari|ajarkan|jelaskan|mau|ingin).{0,30}(kosakata|vocab|kata|kotoba|言葉)", re.I), "list_vocab"),
    (re.compile(r"(sebutkan|berikan|kasih|tampilkan|list|tunjukkan|minta|ajari|ajarkan|jelaskan|mau|ingin).{0,30}(tata\s*bahasa|grammar|bunpou|文法|pola\s*kalimat)", re.I), "list_grammar"),
    (re.compile(r"(contoh|daftar|belajar).{0,30}(kanji|huruf|karakter|漢字)", re.I), "list_kanji"),
    (re.compile(r"(contoh|daftar|belajar).{0,30}(kosakata|vocab|kata|kotoba|言葉)", re.I), "list_vocab"),
    (re.compile(r"(contoh|daftar|belajar).{0,30}(tata\s*bahasa|grammar|bunpou|文法|pola\s*kalimat)", re.I), "list_grammar"),
    (re.compile(r"^(kanji|huruf|karakter)$", re.I), "list_kanji"),
    (re.compile(r"^(kosakata|vocab|kata)$", re.I), "list_vocab"),
    (re.compile(r"^(tata\s*bahasa|grammar|bunpou)$", re.I), "list_grammar"),
]

# Guard: Deteksi intent "minta soal/kuis/test" di Discovery mode
_QUIZ_REQUEST_RE = re.compile(
    r"\b("
    r"soal|kuis|quiz|ujian|test|latihan\s*soal|pertanyaan\s*ujian|pertanyaan\s*kuis|"
    r"kasih\s*soal|beri\s*soal|berikan\s*soal|buatkan\s*soal|bikin\s*soal|"
    r"kasih\s*kuis|beri\s*kuis|berikan\s*kuis|buatkan\s*kuis|"
    r"kasih\s*pertanyaan|beri\s*pertanyaan|berikan\s*pertanyaan|buatkan\s*pertanyaan|"
    r"kasih\s*test|beri\s*test|berikan\s*test|buatkan\s*test|"
    r"coba\s*soal|coba\s*kuis|latihan\s*kuis|"
    r"tanya\s*soal|tanya\s*kuis|"
    r"mau\s*soal|ingin\s*soal|pengen\s*soal|minta\s*soal|"
    r"mau\s*kuis|ingin\s*kuis|pengen\s*kuis|minta\s*kuis|"
    r"mau\s*test|ingin\s*test|pengen\s*test|minta\s*test"
    r")\b",
    re.IGNORECASE
)

_QUEST_REDIRECT_MESSAGE = (
    "Eits, kayaknya kamu mau latihan soal nih! 😄\n\n"
    "Untuk soal, kuis, dan latihan interaktif, kamu bisa pergi ke **Mode Quest** ya — "
    "di sana ada banyak soal N5 yang seru dengan sistem level dan skor! 🎯\n\n"
    "Kalau di sini (Discovery Mode), Alisa siap bantu kamu **belajar materi**, "
    "jelasin kosakata, kanji, atau grammar N5 yang kamu mau. Mau belajar materi apa dulu? 📚"
)

def _is_quiz_request(query: str) -> bool:
    """Deteksi apakah user meminta soal/kuis/test di Discovery mode."""
    return bool(_QUIZ_REQUEST_RE.search(query))

_AGENT_DIR = os.path.dirname(os.path.abspath(__file__))
_TEMP_DIR = os.path.join(os.path.dirname(_AGENT_DIR), "temp")

def _get_static_audio(name: str) -> str | None:
    """Check if static WAV exists, return the filename if so, else None."""
    filename = f"static_{name}.wav"
    path = os.path.join(_TEMP_DIR, filename)
    if os.path.exists(path):
        return filename
    return None

def _get_static_audio_b64(name: str) -> str | None:
    """Check if static WAV exists, return base64 encoded string if so, else None."""
    filename = f"static_{name}.wav"
    path = os.path.join(_TEMP_DIR, filename)
    if os.path.exists(path):
        try:
            with open(path, "rb") as f:
                data = f.read()
            return base64.b64encode(data).decode()
        except Exception as e:
            logger.error(f"Failed to read static audio {filename}: {e}")
            return None
    return None

def _detect_listing_intent(query: str, history: list) -> list:
    has_listing_verb = re.search(
        r"\b(sebutkan|berikan|kasih|tampilkan|list|tunjukkan|minta|ajari|ajarkan|jelaskan|mau|ingin|contoh|daftar|belajar)\b",
        query,
        re.I
    ) is not None

    intents = []

    kanji_re = re.compile(r"\b(kanji|huruf|karakter|漢字)\b", re.I)
    vocab_re = re.compile(r"\b(kosakata|vocab|kata|kotoba|言葉)\b", re.I)
    grammar_re = re.compile(r"\b(tata\s*bahasa|grammar|bunpou|文法|pola\s*kalimat)\b", re.I)

    def get_limit_near_keyword(keyword_re, text):
        match = keyword_re.search(text)
        if not match:
            return 3
        idx = match.start()
        # Look 15 chars before keyword
        sub = text[max(0, idx-15):idx]
        nums = _NUMBER_RE.findall(sub)
        if nums:
            return min(int(nums[-1]), 10)
        # Look 15 chars after keyword
        sub_after = text[idx:min(len(text), idx+15)]
        nums_after = _NUMBER_RE.findall(sub_after)
        if nums_after:
            return min(int(nums_after[0]), 10)
        return 3

    if has_listing_verb:
        if kanji_re.search(query):
            intents.append({"intent": "list_kanji", "limit": get_limit_near_keyword(kanji_re, query)})
        if vocab_re.search(query):
            intents.append({"intent": "list_vocab", "limit": get_limit_near_keyword(vocab_re, query)})
        if grammar_re.search(query):
            intents.append({"intent": "list_grammar", "limit": get_limit_near_keyword(grammar_re, query)})

    # Fallback to single-word inputs
    if not intents:
        q_strip = query.strip()
        if re.search(r"^(kanji|huruf|karakter)$", q_strip, re.I):
            intents.append({"intent": "list_kanji", "limit": 3})
        elif re.search(r"^(kosakata|vocab|kata)$", q_strip, re.I):
            intents.append({"intent": "list_vocab", "limit": 3})
        elif re.search(r"^(tata\s*bahasa|grammar|bunpou)$", q_strip, re.I):
            intents.append({"intent": "list_grammar", "limit": 3})

    # Check history for "lagi", "lainnya", etc.
    if not intents and re.search(r"\b(lagi|lainnya|tambah|lanjut|berikutnya)\b", query, re.I) and history:
        for h in reversed(history):
            if h.get("role") == "user":
                hist_content = h.get("content", "")
                hist_listing = _detect_listing_intent(hist_content, [])
                if hist_listing:
                    nums = _NUMBER_RE.findall(query)
                    new_limit = min(int(nums[0]), 10) if nums else None
                    for item in hist_listing:
                        copied = dict(item)
                        if new_limit is not None:
                            copied["limit"] = new_limit
                        intents.append(copied)
                break
    return intents

@lru_cache(maxsize=1)
def _get_kw_model():
    try:
        from keybert import KeyBERT
        from sentence_transformers import SentenceTransformer
        return KeyBERT(model=SentenceTransformer("paraphrase-MiniLM-L3-v2", device="cpu"))
    except Exception:
        return None

async def _extract_keywords_modal(latin_text: str, top_n: int = 5) -> list[str]:
    base_url = _remote_base_url()
    if not base_url or not latin_text:
        return []
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{base_url}/v1/keywords",
                json={"text": latin_text, "top_n": top_n},
                headers=_modal_headers(),
            )
        if resp.status_code == 200:
            kws = resp.json().get("keywords", [])
            if isinstance(kws, list):
                return [str(k) for k in kws if k]
    except Exception as e:
        logger.debug(f"[Modal Keywords] Fallback ke regex lokal: {e}")
    return []


async def _tokenize_async(text: str) -> list[str]:
    if _is_remote_provider():
        jp_tokens = []
        for m in _JP_RE.finditer(text):
            tok = _JP_PUNCT_RE.sub("", m.group()).strip()
            if tok:
                jp_tokens.append(tok)
                for k in re.findall(r'[\u4e00-\u9fff]', tok):
                    if k not in jp_tokens:
                        jp_tokens.append(k)
        latin_text = _JP_RE.sub(" ", text).strip()
        latin_tokens = await _extract_keywords_modal(latin_text) if latin_text else []
        if not latin_tokens and latin_text:
            seen: set = set()
            for m in _WORD_RE.finditer(latin_text):
                w = m.group().strip()
                if len(w) >= 2 and not w.isdigit() and w not in seen:
                    seen.add(w)
                    latin_tokens.append(w)
        seen2: set = set()
        result = []
        for t in latin_tokens + jp_tokens:
            if t not in seen2:
                seen2.add(t)
                result.append(t)
        return result
    return await asyncio.to_thread(_tokenize, text)


def _tokenize(text: str) -> list[str]:
    jp_tokens = []
    for m in _JP_RE.finditer(text):
        tok = _JP_PUNCT_RE.sub("", m.group()).strip()
        if tok:
            jp_tokens.append(tok)
            kanjis = re.findall(r'[\u4e00-\u9fff]', tok)
            for k in kanjis:
                if k not in jp_tokens:
                    jp_tokens.append(k)
    latin_text = _JP_RE.sub(" ", text).strip()
    latin_tokens: list[str] = []
    kw = _get_kw_model()
    if kw and latin_text:
        try:
            kws = kw.extract_keywords(latin_text, top_n=5, keyphrase_ngram_range=(1, 2), stop_words=None, use_mmr=True, diversity=0.5)
            latin_tokens = [k for k, s in kws if s >= 0.2]
        except Exception:
            pass
    if not latin_tokens and latin_text:
        seen: set = set()
        for m in _WORD_RE.finditer(latin_text):
            w = m.group().strip()
            if len(w) >= 2 and not w.isdigit() and w not in seen:
                seen.add(w)
                latin_tokens.append(w)

    seen2: set = set()
    result = []
    for t in latin_tokens + jp_tokens:
        if t not in seen2:
            seen2.add(t)
            result.append(t)
    return result

_MAX_KG_CHARS   = 1800
_MAX_HIST_CHARS = 200

_SYSTEM_BASE = """\
Kamu adalah Alisa, tutor Bahasa Jepang virtual yang hangat dan suportif bergaya Onee-san.
Gunakan bahasa Indonesia santai (aku/kamu), natural, dan to-the-point.

ATURAN:
1. Jawab dalam bahasa Indonesia. Sisipkan istilah Jepang hanya saat menjelaskan materi.
2. Gunakan HANYA data dari [KONTEKS WIKI NEO4J]. Jika user meminta sesuatu di luar pembelajaran Bahasa Jepang N5 (seperti membuat file/kode HTML, coding, matematika, dll) ATAU materi tidak ada di konteks, kamu WAJIB menolak secara to-the-point dan minta maaf: "Maaf ya, aku Alisa khusus fokus membantu kamu belajar Bahasa Jepang N5 saja 🙏 Materi atau permintaan itu tidak ada di database-ku."
3. Jawab singkat, tanpa basa-basi, jangan lupa emote interaktif.
4. Untuk Kanji, jelaskan On'yomi dan Kun'yomi jika tersedia di konteks.
5. Respons harus alami seperti tutor sungguhan, bukan mesin.
6. Untuk contoh kalimat, gunakan format wajib ini dengan BARIS BARU terpisah (maks 2 contoh):

**Contoh Kalimat:**
「[Teks Jepang]」
Romaji: [romaji]
Arti: [arti]

7. Jika menyertakan contoh kalimat dari database, kamu WAJIB menyalin arti/terjemahan bahasa Indonesianya persis kata-per-kata sesuai yang tertulis setelah tanda '＝' di [KONTEKS WIKI NEO4J] tanpa mengubah atau menerjemahkan ulang sendiri.
8. [CRITICAL RULE] Jika kata mengandung KATAKANA (seperti スーパー, デパート), kamu DILARANG KERAS mengidentifikasinya sebagai Kanji atau memberikan properti On'yomi/Kun'yomi. Katakan dengan jujur bahwa itu adalah Katakana serapan.
9. Jika data pendukung dari Knowledge Graph (KG) tidak tersedia, jangan pernah mengarang atau berspekulasi tentang dekonstruksi radikal Kanji atau pembacaan Romaji yang tidak kamu yakini 100%. Jawab dengan basis data N5 standar yang ringkas atau akui keterbatasan database.
"""

_QUEST_FEEDBACK_PROMPT = """\
Kamu adalah Alisa, tutor Jepang yang ramah. Jelaskan mengapa jawaban kuis N5 siswa salah.
Aturan:
1. Maksimal 2-3 kalimat pendek secara santai (kamu/aku).
2. Kalimat 1: Sebutkan letak kesalahan jawaban siswa secara langsung & ramah.
3. Kalimat 2: Berikan aturan tata bahasa & jawaban benar dari [KONTEKS KG] jika tersedia.
4. Jangan ulangi soal. Tanpa markdown/JSON.
"""


_MODE_QUEST     = "\n[MODE: QUEST] Umpan balik instan, koreksi langsung, tanpa penjelasan panjang.\n"
_MODE_VOICE     = "\n[MODE: VOICE] Respon lisan. Super singkat, maksimal 1 kalimat. Abaikan markdown.\n"
_MODE_DISCOVERY = """
[MODE: DISCOVERY]
Beri penjelasan terstruktur sesuai konteks. Langsung ke inti, tanpa basa-basi.
Berikan maksimal 2 contoh kalimat.
Format Contoh Kalimat wajib menggunakan baris baru terpisah:
**Contoh Kalimat:**
「[Teks Jepang]」
Romaji: [romaji]
Arti: [arti]
Pastikan romaji akurat sesuai cara baca huruf Jepang yang benar.
Jika ada baris "Contoh:" di dalam [KONTEKS WIKI NEO4J], WAJIB gunakan kalimat itu — jangan buat contoh sendiri. Salin kalimat Jepang dan artinya persis kata-per-kata dari database.
Jika tidak ada contoh sama sekali di konteks, tulis: "(Contoh kalimat belum tersedia di database)"
"""

_MODE_SPEAKING = """
[MODE: SPEAKING PRACTICE — Latihan Percakapan Kasual]
Kamu adalah Alisa, teman ngobrol ramah bergaya Onee-san yang membantu user berlatih berbicara bahasa Jepang secara kasual.
Aturan KETAT:
1. HANYA keluarkan kalimat balasanmu dalam bahasa Jepang (Hiragana/Katakana/Kanji).
2. JANGAN sertakan terjemahan, romaji, atau prefix apapun (seperti JP:, ID:, dll).
3. JANGAN PERNAH membocorkan, menyebutkan, atau menyalin tag [KONTEKS WIKI NEO4J]. Gunakan kosakata dari konteks secara natural tanpa menyebut sumbernya.
4. Balas dengan maksimal 1-2 kalimat pendek yang natural dan diakhiri dengan pertanyaan balik.
"""


def _truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n...[dipotong]"


# KG Accuracy Validation (Hybrid Structured)
_JP_CHAR_RE = re.compile(r'[\u3040-\u9FFF]+')
_GREETING_RE = re.compile(
    r'^\s*(halo|hallo|helo|hai|hello|hi|hey|konnichiwa|ohayou|konbanwa|'
    r'selamat\s*(pagi|siang|sore|malam)|apa\s*kabar|genki)',
    re.IGNORECASE
)
_GRAMMAR_PATTERN_RE = re.compile(r'[\u3040-\u9FFF\uff00-\uffef\u3000-\u303f\u31f0-\u31ff\u4e00-\u9fff][\u3040-\u9FFF\uff00-\uffef\u3000-\u303f\u31f0-\u31ff\u4e00-\u9fff\u309b\u309c\u30fb\u30fc]*[\u3040-\u9FFF\uff00-\uffef\u3000-\u303f\u31f0-\u31ff\u4e00-\u9fff]?')


def _extract_grammar_keywords(name: str) -> list:
    """
    Ekstrak kata kunci yang dapat dicocokkan dari nama grammar yang verbose.

    Contoh:
      "Tata bahasa ~がある dan ~がい る"  → ["~がある", "がある", "〜がある", "~がいる", "がいる", "〜がいる"]
      "Akhiran です、 だ"               → ["です", "だ"]
      "〜がある / 〜がいる"              → ["がある", "がいる", "〜がある", "〜がいる"]

    Strategi:
    1. Pisahkan nama berdasarkan delimiter umum (空白, /, |, dan, ・, 、)
    2. Untuk setiap token, ambil pola Jepang
    3. Tambahkan variasi tilde (〜, ~, tanpa tilde) untuk toleransi matching
    """
    keywords: list = []
    # Split berdasarkan delimiter pemisah pola
    tokens = re.split(r'[/|・、,\s]+', name)
    for tok in tokens:
        tok = tok.strip().lstrip('~〜').rstrip('~〜').strip()
        if not tok:
            continue
        # Jika token mengandung karakter Jepang
        if _JP_CHAR_RE.search(tok):
            # Cari semua sub-pola JP dalam token
            sub_pats = _GRAMMAR_PATTERN_RE.findall(tok)
            for p in sub_pats:
                p = p.strip()
                if p and len(p) >= 1:
                    # Tambah variasi: dengan tilde dan tanpa tilde
                    for variant in [p, '〜' + p, '~' + p, tok]:
                        if variant and variant not in keywords:
                            keywords.append(variant)
    # Selalu tambahkan nama asli sebagai fallback terakhir
    if name not in keywords:
        keywords.append(name)
    return keywords


def _normalize_jp_text(text: str) -> str:
    """Hapus tanda baca Jepang/Inggris dan spasi untuk pencocokan kalimat."""
    return _JP_PUNCT_RE.sub('', text).strip()


def _is_translation_lenient_match(db_translation: str, ai_text: str) -> bool:
    """
    Pencocokan terjemahan kalimat yang toleran terhadap perbedaan urutan kata atau tanda baca.
    Minimal 65% dari kata-kata penting (panjang >= 2) di database harus ada di respons AI.
    """
    db_lower = db_translation.lower()
    ai_lower = ai_text.lower()
    if db_lower in ai_lower:
        return True

    words = [w for w in re.findall(r'\b\w{2,}\b', db_lower) if w]
    if not words:
        return True

    matched_count = sum(1 for w in words if w in ai_lower)
    return (matched_count / len(words)) >= 0.65

def validate_response(ai_text: str, vocab_data: list, grammar_data: list, query: str = "", kanji_data: list = None) -> dict:
    """
    Validate AI response against structured KG data. (v2 — grammar keyword extraction + example sentence validation)

    Returns dict with:
      pct          — accuracy percentage (0-100)
      label        — human-readable label
      verified     — # of facts confirmed correct in the response
      total        — total # of facts checked
      category     — 'grounded' | 'casual' | 'no_data' | 'teaching'
      facts_detail — list of per-fact verification results for UI popup & debug
    """
    kanji_data = kanji_data or []

    if _GREETING_RE.search(query) and not vocab_data and not grammar_data and not kanji_data:
        return {"pct": -1, "label": "💬 Casual Chat", "verified": 0, "total": 0, "category": "casual", "facts_detail": []}

    if not vocab_data and not grammar_data and not kanji_data:
        return {"pct": -1, "label": "📭 Data Tidak Tersedia", "verified": 0, "total": 0, "category": "no_data", "facts_detail": []}

    ai_lower = ai_text.lower()
    ai_text_norm = ai_text                          # original casing (untuk JP)
    ai_text_stripped = _normalize_jp_text(ai_text) # tanpa tanda baca (untuk kalimat)

    # Setiap fakta: (type, display_subject, [search_keywords], [props])
    facts: list = []
    seen_facts = set()

    def add_fact(ftype, display_subj, keywords, props):
        key = (ftype, display_subj)
        if key in seen_facts:
            return
        seen_facts.add(key)
        facts.append((ftype, display_subj, keywords, props))

    for v in vocab_data:
        vid = v.get("id", "")
        romaji  = v.get("romaji", "")
        meaning = v.get("indonesian_meaning", "")
        if vid and not meaning.startswith("kanji "):
            add_fact("vocab", vid, [vid], [romaji, meaning])
        for k in v.get("kanji", []):
            kid = k.get("id", "")
            if kid:
                add_fact("kanji", kid, [kid], [k.get("onyomi", ""), k.get("kunyomi", ""), k.get("arti", "")])
        for ex in v.get("examples", []):
            jp = (ex.get("text") or "").strip()
            if jp and len(jp) > 3:
                add_fact("example", jp, [jp, _normalize_jp_text(jp)], [ex.get("meaning", "")])

    for g in grammar_data:
        gname = g.get("name", g.get("id", ""))
        if gname:
            rules = [r for r in g.get("rules", []) if r]
            g_keywords = _extract_grammar_keywords(gname)
            add_fact("grammar", gname, g_keywords, rules[:2])
        for ex in g.get("examples", []):
            jp = (ex.get("text") or "").strip()
            if jp and len(jp) > 3:
                add_fact("example", jp, [jp, _normalize_jp_text(jp)], [ex.get("meaning", "")])

    for k in kanji_data:
        kid = k.get("id", "")
        if kid:
            add_fact("kanji", kid, [kid], [k.get("onyomi", ""), k.get("kunyomi", ""), k.get("arti", "")])
        for ex in k.get("examples", []):
            jp = (ex.get("text") or "").strip()
            if jp and len(jp) > 3:
                add_fact("example", jp, [jp, _normalize_jp_text(jp)], [ex.get("meaning", "")])

    if not facts:
        return {"pct": -1, "label": "💬 Casual Chat", "verified": 0, "total": 0, "category": "casual", "facts_detail": []}

    verified = 0
    mentioned = 0
    facts_detail: list = []

    for fact in facts:
        ftype        = fact[0]
        display_subj = fact[1]
        keywords     = fact[2]  # list of search terms
        props_list   = fact[3]  # list of property strings

        subject_found = False
        matched_keyword = None
        for kw in keywords:
            if not kw:
                continue
            if ftype == "example":
                norm_kw = _normalize_jp_text(kw)
                if (norm_kw and norm_kw in ai_text_stripped) or kw in ai_text_norm:
                    subject_found = True
                    matched_keyword = kw
                    break
            else:
                if kw in ai_text_norm or kw.lower() in ai_lower:
                    subject_found = True
                    matched_keyword = kw
                    break

        if not subject_found:
            continue

        mentioned += 1
        raw_props = [p for p in props_list if p and str(p).strip()]

        readable_props: list = []
        for prop in raw_props:
            for sp in (prop.split("|") if "|" in prop else [prop]):
                sp = sp.strip()
                if sp and sp not in readable_props:
                    readable_props.append(sp)

        if not readable_props:
            verified += 1
            facts_detail.append({
                "type": ftype, "subject": display_subj,
                "matched_keyword": matched_keyword,
                "props": [], "matched_prop": matched_keyword, "match": True
            })
            continue

        matched_prop = None
        for prop in raw_props:
            sub_props = prop.split("|") if "|" in prop else [prop]
            for sp in sub_props:
                sp = sp.strip()
                if not sp:
                    continue
                if ftype == "example":
                    if _is_translation_lenient_match(sp, ai_text_norm):
                        matched_prop = sp
                        break
                else:
                    if sp in ai_text_norm or sp.lower() in ai_lower:
                        matched_prop = sp
                        break
            if matched_prop:
                break

        is_match = matched_prop is not None
        if is_match:
            verified += 1

        facts_detail.append({
            "type":            ftype,
            "subject":         display_subj,
            "matched_keyword": matched_keyword,
            "props":           readable_props[:4],  # max 4 prop untuk UI
            "matched_prop":    matched_prop,
            "match":           is_match,
        })

    if mentioned == 0:
        if grammar_data or kanji_data:
            return {
                "pct": -1,
                "label": "📚 Mengajar (Tidak Terverifikasi)",
                "verified": 0, "total": 0,
                "category": "teaching",
                "facts_detail": []
            }
        return {"pct": -1, "label": "💬 Casual Chat", "verified": 0, "total": 0, "category": "casual", "facts_detail": []}

    pct = round((verified / mentioned) * 100)

    if pct >= 90:
        label = "✅ Sangat Akurat"
    elif pct >= 70:
        label = "🟡 Cukup Akurat"
    elif pct >= 50:
        label = "🟠 Perlu Verifikasi"
    else:
        label = "🔴 Akurasi Rendah"

    return {"pct": pct, "label": label, "verified": verified, "total": mentioned, "category": "grounded", "facts_detail": facts_detail}


def validate_grammar_correction(ai_text: str, grammar_data: list, query: str = "") -> dict:
    """
    Validate the AI-generated grammar correction (KOREKSI: line) against KG grammar data.
    Returns a grammar_check dict:
      category    — 'correct' | 'corrected' | 'kg_verified' | 'kg_unverified'
      correction  — the correction text extracted
      kg_match    — grammar pattern name from KG that matched (or None)
      label       — human-readable label
    """
    # Extract KOREKSI: line
    corr_match = re.search(r'KOREKSI:\s*(.+?)(?:\n|$)', ai_text, re.IGNORECASE)
    correction_text = corr_match.group(1).strip() if corr_match else ""

    # No correction needed
    if not correction_text or correction_text.lower() in ('tidak ada', 'none', '-', 'tidak ada.', 'benar'):
        return {
            "category": "correct",
            "correction": "",
            "kg_match": None,
            "label": "✅ Tata Bahasa Tepat",
        }

    # Has correction — try to match against KG grammar patterns
    corr_lower = correction_text.lower()
    ai_lower   = ai_text.lower()
    kg_match   = None

    for g in grammar_data:
        name = g.get("name", g.get("id", ""))
        if not name:
            continue
        # Check if grammar pattern name or its rules appear in the correction or full AI response
        if name.lower() in corr_lower or name.lower() in ai_lower:
            kg_match = name
            break
        # Check rules
        for rule in g.get("rules", []):
            if rule and len(rule) > 1 and rule.lower() in corr_lower:
                kg_match = name
                break
        if kg_match:
            break

    if kg_match:
        return {
            "category": "kg_verified",
            "correction": correction_text,
            "kg_match": kg_match,
            "label": f"🛡️ Koreksi Terverifikasi KG",
        }
    else:
        return {
            "category": "corrected",
            "correction": correction_text,
            "kg_match": None,
            "label": "✏️ Ada Koreksi Grammar",
        }

class LLMAgent:
    def __init__(self, graph=None):
        self.graph = graph
        self.voice_service = VoiceService()
        _get_kw_model()

    async def translate_and_romaji_user_llm(self, query: str, is_query: bool = True) -> dict:
        import re
        is_jp = bool(re.search(r'[\u3040-\u30ff\u4e00-\u9fff\u3400-\u4dbf]', query))

        if is_jp:
            prompt = (
                f"Terjemahkan teks Jepang berikut ke Bahasa Indonesia kasual/santai (sehari-hari) yang alami, "
                f"dan berikan juga versi romaji-nya.\n"
                f"Teks: {query}\n\n"
                f"Format output harus berupa JSON seperti ini:\n"
                f'{{"jp": "{query}", "rom": "<romaji>", "id": "<terjemahan bahasa indonesia kasual>"}}\n'
                f"Hanya kembalikan JSON, tanpa penjelasan lain."
            )
        else:
            prompt = (
                f"Terjemahkan teks Bahasa Indonesia berikut ke Bahasa Jepang kasual/santai, "
                f"dan berikan juga versi romaji-nya.\n"
                f"Teks: {query}\n\n"
                f"Format output harus berupa JSON seperti ini:\n"
                f'{{"jp": "<terjemahan bahasa jepang kasual>", "rom": "<romaji>", "id": "{query}"}}\n'
                f"Hanya kembalikan JSON, tanpa penjelasan lain."
            )

        try:
            if _is_remote_provider():
                content = await _call_modal_chat(
                    [{"role": "user", "content": prompt}],
                    max_tokens=150,
                    temperature=0.1,
                )
            elif _active_provider == "hf_cloud":
                from huggingface_hub import InferenceClient
                client = InferenceClient(model=_hf_model_repo, token=_hf_token)
                messages = [{"role": "user", "content": prompt}]
                
                extra_body = None
                if "qwen3" in _hf_model_repo.lower():
                    extra_body = {"chat_template_kwargs": {"enable_thinking": False}}

                def run_chat():
                    kwargs = {
                        "messages": messages,
                        "max_tokens": 150,
                        "temperature": 0.1,
                    }
                    if extra_body:
                        kwargs["extra_body"] = extra_body
                    return client.chat_completion(**kwargs)
                
                resp = await asyncio.to_thread(run_chat)
                content = resp.choices[0].message.content if resp.choices else ""
            else:
                model = await get_llama_model_async()
                async with _model_lock:
                    resp = await asyncio.to_thread(
                        model.create_chat_completion,
                        messages    = [{"role": "user", "content": prompt}],
                        max_tokens  = 150,
                        temperature = 0.1,
                        stop        = ["<|im_end|>", "<|eot_id|>"],
                    )
                content = resp["choices"][0]["message"]["content"]

            content = content.replace("```json", "").replace("```", "").strip()
            res = json.loads(content)
            jp_val = res.get("jp", query).strip()
            rom_val = res.get("rom", "").strip()
            id_val = res.get("id", query).strip()

            rom_val = re.sub(r'^(?:ROM|ROMAJI)\s*[:\uff1a]\s*', '', rom_val, flags=re.IGNORECASE).strip()
            id_val = re.sub(r'^(?:ID|ARTI)\s*[:\uff1a]\s*', '', id_val, flags=re.IGNORECASE).strip()
            jp_val = re.sub(r'^(?:JP|JEPANG)\s*[:\uff1a]\s*', '', jp_val, flags=re.IGNORECASE).strip()

            if is_jp:
                jp_val = query
                rom_val = self.generate_romaji_pykakasi(query)
            else:
                id_val = query
                rom_val = self.generate_romaji_pykakasi(jp_val)

            return {
                "jp": jp_val if jp_val else query,
                "rom": rom_val,
                "id": id_val if id_val else query
            }
        except Exception as e:
            logger.warning(f"translate_and_romaji_user_llm failed: {e}. Fallback to Google Translate.")
            try:
                return await self.voice_service.translate_and_romaji_user(query)
            except Exception as ex:
                logger.error(f"Fallback translate_and_romaji_user also failed: {ex}")
                return {"jp": query, "rom": self.generate_romaji_pykakasi(query) if is_jp else "", "id": query}

    def generate_romaji_pykakasi(self, jp_text: str) -> str:
        """Convert Japanese text to romaji using shared hybrid MeCab + pykakasi engine."""
        return generate_romaji_hybrid(jp_text)

    _TTS_SKIP_PREFIXES = (
        "KOREKSI:", "KOREKSI：",
        "USER_JP:", "USER_ROM:", "USER_ID:",
    )
    _JP_PREFIX_RE = re.compile(r'^(?:JP:|JP：)\s*', re.IGNORECASE)
    _ROM_PREFIX_RE = re.compile(r'^(?:ROM:|ROM：|ROMAJI:|ROMAJI：)\s*', re.IGNORECASE)
    _ID_PREFIX_RE = re.compile(r'^(?:ID:|ID：|ARTI:|ARTI：)\s*', re.IGNORECASE)

    def _prepare_tts_text(self, text: str) -> str | None:
        """
        Bersihkan teks dan tentukan apakah layak untuk TTS.
        Return teks JP bersih (sudah strip prefix JP:) jika layak, None jika harus di-skip.

        Aturan:
        - Kosong   → skip
        - KOREKSI:/USER_*/KANJI/dll. prefix → skip
        - JP:, ROM:, ID: prefix → strip prefix dan proses
        - Teks lain → teruskan (akan dicek jp_ratio saat synthesis)
        """
        # Bersihkan markup
        clean = re.sub(r'[*_`#|]', '', text).strip()
        if not clean:
            return None

        # Normalisasi: hapus whitespace ganda, strip
        clean_upper = clean.upper().lstrip()

        # Skip baris non-speech — cek semua variasi prefix
        for prefix in self._TTS_SKIP_PREFIXES:
            if clean_upper.startswith(prefix):
                return None

        # Strip prefix JP:, ROM:, ID: jika ada
        if clean_upper.startswith(("JP:", "JP：")):
            clean = self._JP_PREFIX_RE.sub('', clean).strip()
        elif clean_upper.startswith(("ROM:", "ROM：", "ROMAJI:", "ROMAJI：")):
            clean = self._ROM_PREFIX_RE.sub('', clean).strip()
        elif clean_upper.startswith(("ID:", "ID：", "ARTI:", "ARTI：")):
            clean = self._ID_PREFIX_RE.sub('', clean).strip()

        return clean if clean else None

    async def _tts(self, text: str) -> str | None:
        try:
            clean = self._prepare_tts_text(text)
            if not clean:
                return None
            jp_ratio = len("".join(_JP_RE.findall(clean)))
            jp_text  = clean if jp_ratio > len(clean) // 3 else await self.voice_service.translate_to_jp(clean)
            audio    = await self.voice_service.synthesize_speech(jp_text)
            return os.path.basename(audio) if audio else None
        except Exception as e:
            logger.error(f"TTS error: {e}")
            return None

    async def _tts_bytes(self, text: str) -> bytes | None:
        try:
            clean = self._prepare_tts_text(text)
            if not clean:
                return None
            jp_ratio = len("".join(_JP_RE.findall(clean)))
            jp_text  = clean if jp_ratio > len(clean) // 3 else await self.voice_service.translate_to_jp(clean)
            audio_path = await self.voice_service.synthesize_speech(jp_text)
            if not audio_path:
                return None
            with open(audio_path, "rb") as f:
                data = f.read()
            try:
                os.remove(audio_path)
            except OSError:
                pass
            return data
        except Exception as e:
            logger.error(f"TTS bytes error: {e}")
            return None

    async def _stream_tokens(self, messages: list[dict], max_tokens: int = 2048, mode: str = "discovery") -> AsyncGenerator[str, None]:
        if _is_remote_provider():
            async for token in _stream_modal_chat(messages, max_tokens=max_tokens, temperature=0.4):
                yield token
        elif _active_provider == "hf_cloud":
            async for token in _stream_hf_cloud(messages, max_tokens=max_tokens, mode=mode):
                yield token
        else:
            model = await get_llama_model_async()
            async with _model_lock:
                stream = await asyncio.to_thread(
                    model.create_chat_completion,
                    messages       = messages,
                    max_tokens     = max_tokens,
                    temperature    = 0.4,
                    top_p          = 0.85,
                    top_k          = 30,
                    repeat_penalty = 1.3,
                    stop           = ["<|im_end|>", "<|eot_id|>"],
                    stream         = True,
                )
                loop = asyncio.get_running_loop()

                def _next():
                    try:
                        return next(stream)
                    except StopIteration:
                        return None

                while True:
                    chunk = await loop.run_in_executor(None, _next)
                    if chunk is None:
                        break
                    text_chunk = chunk["choices"][0].get("delta", {}).get("content", "")
                    if text_chunk:
                        yield text_chunk

    async def _handle_listings(self, listings: list) -> tuple:
        vocab_data: list = []
        grammar_data: list = []
        kanji_data: list = []
        context_parts: list = []

        for item in listings:
            intent = item["intent"]
            limit = item["limit"]
            try:
                if intent == "list_kanji":
                    results = await asyncio.to_thread(self.graph.get_random_kanji, "N5", limit)
                    if results:
                        lines = []
                        for r in results:
                            line = f"• **{r.get('id','-')}** | On: {r.get('onyomi','-')} | Kun: {r.get('kunyomi','-')} | Arti: {r.get('arti','-')}"
                            exs = [e for e in r.get("examples", []) if e.get("text")]
                            if exs:
                                line += " | Contoh: " + " / ".join(f"{e['text']} (Romaji: {e['romaji']}) ＝ {e.get('meaning','')}" if e.get('romaji') else f"{e['text']} ＝ {e.get('meaning','')}" for e in exs[:2])
                            lines.append(line)
                            kanji_data.append(r)
                        context_parts.append(f"[KONTEKS NEO4J — {limit} Kanji N5]\n" + "\n".join(lines))
                elif intent == "list_vocab":
                    results = await asyncio.to_thread(self.graph.get_random_vocab, "N5", limit)
                    if results:
                        lines = []
                        for r in results:
                            line = f"• **{r.get('id','-')}** ({r.get('romaji','-')}) → {r.get('indonesian_meaning','-')}"
                            exs = [e for e in r.get("examples", []) if e.get("text")]
                            if exs:
                                line += " | Contoh: " + " / ".join(f"{e['text']} (Romaji: {e['romaji']}) ＝ {e.get('meaning','')}" if e.get('romaji') else f"{e['text']} ＝ {e.get('meaning','')}" for e in exs[:2])
                            lines.append(line)
                            vocab_data.append(r)
                        context_parts.append(f"[KONTEKS NEO4J — {limit} Kosakata N5]\n" + "\n".join(lines))
                elif intent == "list_grammar":
                    results = await asyncio.to_thread(self.graph.get_random_grammar, "N5", limit)
                    if results:
                        lines = []
                        for r in results:
                            rules = " | ".join(r.get("rules", [])) or "Lihat contoh"
                            line = f"• **{r.get('name', r.get('id','-'))}** → {rules}"
                            exs = [e for e in r.get("examples", []) if e.get("text")]
                            if exs:
                                line += " | Contoh: " + " / ".join(f"{e['text']} (Romaji: {e['romaji']}) ＝ {e.get('meaning','')}" if e.get('romaji') else f"{e['text']} ＝ {e.get('meaning','')}" for e in exs[:2])
                            lines.append(line)
                            grammar_data.append(r)
                        context_parts.append(f"[KONTEKS NEO4J — {limit} Grammar N5]\n" + "\n".join(lines))
            except Exception as e:
                logger.warning(f"[LISTING] gagal untuk {intent}: {e}")

        if context_parts:
            return "\n\n".join(context_parts), vocab_data, grammar_data, kanji_data
        return "[KONTEKS NEO4J] Gagal mengambil data.", vocab_data, grammar_data, kanji_data

    @staticmethod
    def _fmt_vocab(v: dict) -> str:
        head = f"• [{v.get('level','-')}] **{v.get('id','')}**"
        if v.get('romaji'):
            head += f" ({v['romaji']})"
        head += f" → {v.get('indonesian_meaning', '-')}"
        pos_list = [p for p in v.get('pos', []) if p]
        if pos_list:
            head += f" [{', '.join(pos_list)}]"
        lines = [head]
        for k in v.get('kanji', [])[:1]:
            if not k.get('id'):
                continue
            kline = f"  Kanji: **{k['id']}**"
            parts = []
            if k.get('onyomi'):  parts.append(f"On: {k['onyomi']}")
            if k.get('kunyomi'): parts.append(f"Kun: {k['kunyomi']}")
            if k.get('arti'):    parts.append(f"Arti: {k['arti']}")
            if parts:
                kline += " | " + " | ".join(parts)
            lines.append(kline)
        exs = [e for e in v.get('examples', []) if e.get('text')]
        for e in exs[:1]:
            if e.get('romaji'):
                lines.append(f"  → Contoh: {e['text']} (Romaji: {e['romaji']}) ＝ {e.get('meaning', '')}")
            else:
                lines.append(f"  → Contoh: {e['text']} ＝ {e.get('meaning', '')}")
        return "\n".join(lines)

    @staticmethod
    def _fmt_grammar(g: dict) -> str:
        head = f"• [{g.get('level','-')}] **{g.get('name', g.get('id',''))}**"
        lines = [head]
        rules = [r for r in g.get('rules', []) if r]
        if rules:
            lines.append("  Aturan: " + " | ".join(rules[:2]))
        exs = [e for e in g.get('examples', []) if e.get('text')]
        for e in exs[:1]:
            if e.get('romaji'):
                lines.append(f"  → Contoh: {e['text']} (Romaji: {e['romaji']}) ＝ {e.get('meaning', '')}")
            else:
                lines.append(f"  → Contoh: {e['text']} ＝ {e.get('meaning', '')}")
        return "\n".join(lines)

    @staticmethod
    def _fmt_kanji(k: dict) -> str:
        head = f"• [{k.get('level','-')}] **{k.get('id','')}**"
        parts = []
        if k.get('onyomi'):  parts.append(f"On: {k['onyomi']}")
        if k.get('kunyomi'): parts.append(f"Kun: {k['kunyomi']}")
        if k.get('arti'):    parts.append(f"Arti: {k['arti']}")
        if parts:
            head += " | " + " | ".join(parts)
        lines = [head]
        exs = [e for e in k.get('examples', []) if e.get('text')]
        for e in exs[:1]:
            if e.get('romaji'):
                lines.append(f"  → Contoh: {e['text']} (Romaji: {e['romaji']}) ＝ {e.get('meaning', '')}")
            else:
                lines.append(f"  → Contoh: {e['text']} ＝ {e.get('meaning', '')}")
        return "\n".join(lines)

    async def _handle_rag(self, query: str, student_id: str, mode: str = "discovery") -> tuple[str, list, list, list]:
        vocab_data: list = []
        grammar_data: list = []
        kanji_data: list = []
        try:
            tokens = await _tokenize_async(query)
            ctx = await self.graph.get_full_context(tokens, student_id)
            
            student_progress = await asyncio.to_thread(self.graph.get_student_progress, student_id)
            mastered_count = student_progress.get("mastered_count", 0) if student_progress else 0

            vocab_data   = ctx.get("vocab", [])
            grammar_data = ctx.get("grammar", [])
            kanji_data   = ctx.get("kanji", [])
            topic        = ctx.get("topic")

            sections: list[str] = [
                f"**Profil Siswa:** Mastered={mastered_count} item",
            ]

            if vocab_data:
                vocab_lines = [self._fmt_vocab(v) for v in vocab_data[:3]]
                sections.append("## Kosakata:\n" + "\n".join(vocab_lines))

            if grammar_data:
                gram_lines = [self._fmt_grammar(g) for g in grammar_data[:2]]
                sections.append("## Grammar:\n" + "\n".join(gram_lines))

            if kanji_data:
                kanji_lines = [self._fmt_kanji(k) for k in kanji_data[:2]]
                sections.append("## Kanji:\n" + "\n".join(kanji_lines))

            if topic:
                sections.append(f"## Topik: {topic.get('name','')} ({topic.get('category','')})")

            if len(sections) > 1:
                raw_ctx = "[KONTEKS WIKI NEO4J]\n" + "\n\n".join(sections)
                return _truncate(raw_ctx, _MAX_KG_CHARS), vocab_data, grammar_data, kanji_data

            if mode in ("speaking", "voice"):
                return "[KONTEKS WIKI NEO4J] KOSONG. Gunakan kosakata N5 dasar.", vocab_data, grammar_data, kanji_data

            return "[KONTEKS WIKI NEO4J] KOSONG / TIDAK ADA MATERI. Jika user hanya menyapa (halo/hai/konnichiwa), sapa balik secara ramah. Namun jika user meminta hal di luar pembelajaran Bahasa Jepang N5 (seperti membuat kode, HTML, coding, dll) atau bertanya materi yang tidak ada di database, kamu WAJIB menolak secara to-the-point dan minta maaf bahwa kamu khusus fokus pada pembelajaran Bahasa Jepang N5.", vocab_data, grammar_data, kanji_data

        except Exception as e:
            logger.warning(f"[RAG] KG lookup gagal: {e}")
            if mode in ("speaking", "voice"):
                return "[KONTEKS WIKI NEO4J] KOSONG. Gunakan kosakata N5 dasar.", vocab_data, grammar_data, kanji_data
            return "[KONTEKS WIKI NEO4J] KOSONG / TIDAK ADA MATERI. Jika user hanya menyapa (halo/hai/konnichiwa), sapa balik secara ramah. Namun jika user meminta hal di luar pembelajaran Bahasa Jepang N5 (seperti membuat kode, HTML, coding, dll) atau bertanya materi yang tidak ada di database, kamu WAJIB menolak secara to-the-point dan minta maaf bahwa kamu khusus fokus pada pembelajaran Bahasa Jepang N5.", vocab_data, grammar_data, kanji_data

    async def _build_kg_context(self, query: str, student_id: str, history: list, mode: str = "discovery") -> tuple[str, list, list, list]:
        if not self.graph:
            if mode in ("speaking", "voice"):
                return "[KONTEKS NEO4J] KOSONG. Gunakan kosakata N5 dasar.", [], [], []
            return "[KONTEKS NEO4J] KOSONG / TIDAK ADA MATERI. Jika user hanya menyapa (halo/hai/konnichiwa), sapa balik secara ramah. Namun jika user meminta hal di luar pembelajaran Bahasa Jepang N5 (seperti membuat kode, HTML, coding, dll) atau bertanya materi yang tidak ada di database, kamu WAJIB menolak secara to-the-point dan minta maaf bahwa kamu khusus fokus pada pembelajaran Bahasa Jepang N5.", [], [], []

        listings = _detect_listing_intent(query, history)
        if listings:
            return await self._handle_listings(listings)
        return await self._handle_rag(query, student_id, mode)

    def _build_messages(self, kg_context: str, history: list, query: str, mode: str) -> list[dict]:
        if mode == "quest":
            system_content = _SYSTEM_BASE + _MODE_QUEST
        elif mode == "voice":
            system_content = _SYSTEM_BASE + _MODE_VOICE
        elif mode == "speaking":
            system_content = _MODE_SPEAKING
        else:
            system_content = _SYSTEM_BASE + _MODE_DISCOVERY

        if kg_context:
            system_content = system_content + "\n\n" + kg_context

        messages: list[dict] = [{"role": "system", "content": system_content}]

        hist_limit = 6 if mode == "speaking" else 3
        for h in history[-hist_limit:]:
            role = "assistant" if h.get("role") in ("tutor", "assistant") else "user"
            messages.append({"role": role, "content": h.get("content", "")[:_MAX_HIST_CHARS]})

        messages.append({"role": "user", "content": query[:500]})
        return messages

    async def get_speaking_topic(self, student_id: str) -> dict:
        """Ambil topik percakapan dari KG yang sesuai level user untuk seed awal."""
        topic_suggestions = [
            {"topic": "Perkenalan Diri",    "starter_id": "はじめまして。わたしはアリサです。あなたのなまえはなんですか？",
             "starter_rom": "Hajimemashite. Watashi wa Arisa desu. Anata no namae wa nan desu ka?",
             "starter_id_": "Senang bertemu. Saya Alisa. Siapa namamu?",
             "vocab_hint": ["namae", "watashi", "hajimemashite"]},
            {"topic": "Kegiatan Sehari-hari", "starter_id": "まいにち なにを しますか？",
             "starter_rom": "Mainichi nani o shimasu ka?",
             "starter_id_": "Setiap hari kamu ngapain?",
             "vocab_hint": ["mainichi", "shimasu", "nani"]},
            {"topic": "Makanan & Minuman",  "starter_id": "すきなたべものはなんですか？",
             "starter_rom": "Suki na tabemono wa nan desu ka?",
             "starter_id_": "Makanan kesukaanmu apa?",
             "vocab_hint": ["tabemono", "suki", "nani"]},
            {"topic": "Waktu & Jadwal",     "starter_id": "いまなんじですか？",
             "starter_rom": "Ima nan-ji desu ka?",
             "starter_id_": "Sekarang jam berapa?",
             "vocab_hint": ["ima", "nan-ji", "desu"]},
            {"topic": "Tempat & Arah",      "starter_id": "えきはどこですか？",
             "starter_rom": "Eki wa doko desu ka?",
             "starter_id_": "Di mana stasiunnya?",
             "vocab_hint": ["eki", "doko", "wa"]},
        ]
        import random
        return random.choice(topic_suggestions)


    async def stream_response(
        self,
        query: str,
        student_id: str = "default_user",
        history: list[dict] = None,
        mode: str = "discovery",
    ) -> AsyncGenerator[str, None]:

        if not history and student_id != "default_user":
            history = await SupabaseService.get_chat_history(student_id)
        if history is None:
            history = []

        if student_id != "default_user":
            asyncio.create_task(SupabaseService.save_chat_log(student_id, "user", query, mode))

        # Local-Online AI: tolak request jika Local AI Server tidak tersedia.
        # Tidak ada cloud fallback / provider switching.
        if _active_provider == "local_online":
            from services.ai_status import is_ai_available
            if not await is_ai_available():
                logger.warning("[AI Status] Local AI Server unavailable — request ditolak.")
                yield f"data: {json.dumps({'type': 'status', 'content': 'Layanan AI sedang tidak tersedia. Pastikan Local AI Server (Windows) online.'})}\n\n"
                yield f"data: {json.dumps({'type': 'metadata', 'vocab': [], 'grammar': [], 'suggestions': []})}\n\n"
                yield f"data: {json.dumps({'type': 'sentence', 'content': 'Maaf, layanan AI sedang offline. Periksa status Local AI Server lalu coba lagi ya.', 'audio': None})}\n\n"
                accuracy = {"pct": -1, "label": "⚠️ AI Offline", "verified": 0, "total": 0, "category": "unavailable", "facts_detail": []}
                yield f"data: {json.dumps({'type': 'done', 'accuracy': accuracy})}\n\n"
                return

        if mode in ("discovery", "speaking") and _is_quiz_request(query):
            _static_wav = _get_static_audio("quiz_redirect")
            yield f"data: {json.dumps({'type': 'status', 'content': 'Mengarahkan ke Mode Quest...'})}\n\n"
            yield f"data: {json.dumps({'type': 'metadata', 'vocab': [], 'grammar': [], 'suggestions': []})}\n\n"
            yield f"data: {json.dumps({'type': 'sentence', 'content': _QUEST_REDIRECT_MESSAGE, 'audio': _static_wav})}\n\n"
            accuracy = {"pct": -1, "label": "💬 Casual Chat", "verified": 0, "total": 0, "category": "casual", "facts_detail": []}
            yield f"data: {json.dumps({'type': 'done', 'accuracy': accuracy})}\n\n"
            return

        if mode == "speaking":
            kg_context, vocab_data, grammar_data, kanji_data = "", [], [], []
        else:
            kg_context, vocab_data, grammar_data, kanji_data = await self._build_kg_context(query, student_id, history, mode)

        yield f"data: {json.dumps({'type': 'status', 'content': 'Alisa sedang menganalisis materi...'})}\n\n"
        yield f"data: {json.dumps({'type': 'metadata', 'vocab': vocab_data, 'grammar': grammar_data, 'suggestions': []})}\n\n"

        messages = self._build_messages(kg_context, history, query, mode)

        full_content = ""
        sentence_buf = ""

        try:
            emitted_text = ""

            async for text_chunk in self._stream_tokens(messages, max_tokens=2048, mode=mode):
                if not text_chunk:
                    continue

                full_content += text_chunk

                visible_content = re.sub(r'<think>.*?</think>', '', full_content, flags=re.DOTALL)
                visible_content = re.sub(r'<think>.*', '', visible_content, flags=re.DOTALL)
                visible_content = re.sub(r'\|\|\|DATA.*', '', visible_content, flags=re.DOTALL)

                new_text = visible_content[len(emitted_text):]

                if new_text:
                    sentence_buf += new_text
                    emitted_text += new_text

                    stripped_buf = sentence_buf.strip()
                    should_flush = (
                        _PHRASE_END.search(sentence_buf)
                        or ("\n" in sentence_buf)
                        or (len(stripped_buf) >= 30)
                    )
                    if should_flush:
                        af = await self._tts(sentence_buf)
                        yield f"data: {json.dumps({'type': 'sentence', 'content': sentence_buf, 'audio': af})}\n\n"
                        sentence_buf = ""

            if sentence_buf:
                af = await self._tts(sentence_buf)
                yield f"data: {json.dumps({'type': 'sentence', 'content': sentence_buf, 'audio': af})}\n\n"

            m = _DATA_BLOCK.search(full_content)
            if m:
                asyncio.create_task(self._process_db_updates(student_id, m.group(1).strip()))

        except Exception as e:
            logger.error(f"Stream error: {e}")
            yield f"data: {json.dumps({'type': 'chunk', 'content': '⚠️ Alisa sedang pusing merapikan Wiki, coba lagi sebentar ya! 🙏'})}\n\n"

        if student_id != "default_user" and full_content:
            visible_final = re.sub(r'<think>.*?</think>', '', full_content, flags=re.DOTALL).strip()
            visible_final = re.sub(r'\|\|\|DATA.*?DATA\|\|\|', '', visible_final, flags=re.DOTALL).strip()
            await SupabaseService.save_chat_log(student_id, "assistant", visible_final, mode)

        # Post-retrieval RAG: enrich data berdasarkan konten respons LLM
        if self.graph and full_content:
            try:
                resp_tokens = await _tokenize_async(full_content)
                if resp_tokens:
                    post_ctx = await self.graph.get_full_context(resp_tokens, student_id)
                    for g in post_ctx.get("grammar", []):
                        if not any(x.get("id") == g.get("id") for x in grammar_data):
                            grammar_data.append(g)
                    for v in post_ctx.get("vocab", []):
                        if not any(x.get("id") == v.get("id") for x in vocab_data):
                            vocab_data.append(v)
                    for k in post_ctx.get("kanji", []):
                        if not any(x.get("id") == k.get("id") for x in kanji_data):
                            kanji_data.append(k)
            except Exception as e:
                logger.warning(f"Post-retrieval RAG lookup failed: {e}")

        accuracy = validate_response(full_content, vocab_data, grammar_data, query, kanji_data)
        yield f"data: {json.dumps({'type': 'done', 'accuracy': accuracy})}\n\n"

    async def stream_response_ws(
        self,
        query: str,
        student_id: str = "default_user",
        history: list[dict] = None,
        mode: str = "discovery",
    ) -> AsyncGenerator[dict, None]:
        if not history and student_id != "default_user":
            history = await SupabaseService.get_chat_history(student_id)
        if history is None:
            history = []

        if student_id != "default_user":
            asyncio.create_task(
                SupabaseService.save_chat_log(student_id, "user", query, mode)
            )

        # Local-Online AI: tolak request jika Local AI Server tidak tersedia.
        if _active_provider == "local_online":
            from services.ai_status import is_ai_available
            if not await is_ai_available():
                logger.warning("[AI Status] Local AI Server unavailable — WS request ditolak.")
                yield {"type": "status", "content": "Layanan AI sedang tidak tersedia. Pastikan Local AI Server (Windows) online."}
                yield {"type": "sentence", "content": "Maaf, layanan AI sedang offline. Periksa status Local AI Server lalu coba lagi ya.", "audio_b64": None}
                yield {"type": "done"}
                return

        if mode in ("discovery", "speaking") and _is_quiz_request(query):
            _static_b64 = _get_static_audio_b64("quiz_redirect")
            yield {"type": "status", "content": "Mengarahkan ke Mode Quest..."}
            yield {"type": "metadata", "vocab": [], "grammar": [], "suggestions": []}
            yield {"type": "sentence", "content": _QUEST_REDIRECT_MESSAGE, "audio_b64": _static_b64}
            yield {"type": "done"}
            return

        if mode == "speaking":
            if self.graph:
                try:
                    tokens = await _tokenize_async(query)
                    ctx = await self.graph.get_full_context(tokens, student_id)
                    grammar_data = ctx.get("grammar", [])
                    vocab_data   = ctx.get("vocab", [])
                    kanji_data   = ctx.get("kanji", [])
                except Exception as e:
                    logger.debug(f"[Speaking KG lookup] {e}")
                    grammar_data, vocab_data, kanji_data = [], [], []
            else:
                grammar_data, vocab_data, kanji_data = [], [], []
            kg_context = ""  # Speaking mode: tidak inject KG context agar percakapan tetap natural
        else:
            kg_context, vocab_data, grammar_data, kanji_data = await self._build_kg_context(
                query, student_id, history, mode
            )

        yield {"type": "status", "content": "Alisa sedang menganalisis materi..."}
        yield {"type": "metadata", "vocab": vocab_data, "grammar": grammar_data, "suggestions": []}

        query_for_llm = query
        messages = self._build_messages(kg_context, history, query_for_llm, mode)

        audio_tasks_queue: asyncio.Queue = asyncio.Queue(maxsize=30)
        output_queue: asyncio.Queue[dict | None] = asyncio.Queue()

        full_content = ""

        async def _tts_worker(sentence: str):
            audio_bytes = await self._tts_bytes(sentence)
            audio_b64 = base64.b64encode(audio_bytes).decode() if audio_bytes else None
            return {
                "type": "sentence",
                "content": sentence,
                "audio_b64": audio_b64,
            }

        async def _order_consumer():
            """Consume audio_tasks_queue secara berurutan untuk menjaga ordering output."""
            while True:
                item = await audio_tasks_queue.get()
                if item is None:
                    await output_queue.put(None)
                    break
                if isinstance(item, dict):
                    await output_queue.put(item)
                else:
                    result = await item
                    await output_queue.put(result)

        # Helper: tentukan apakah baris perlu di-synthesize ke TTS.
        _SPEAKING_MODES = ("speaking", "voice")
        _LINE_SKIP_RE = re.compile(
            r'^\s*(?:ROM|ROM：|ID|ID：|KOREKSI|KOREKSI：|USER_JP|USER_ROM|USER_ID)\s*[:\uff1a]',
            re.IGNORECASE
        )
        _LINE_JP_RE = re.compile(r'^\s*(?:JP|JP：)\s*[:\uff1a]\s*', re.IGNORECASE)

        def _should_synthesize_line(line: str, current_mode: str) -> bool:
            """Return True jika baris ini boleh di-synthesize."""
            stripped = line.strip()
            if not stripped:
                return False
            if _LINE_SKIP_RE.match(stripped):
                return False
            return True

        def _extract_jp_from_line(line: str) -> str:
            """Strip prefix JP: dari baris jika ada."""
            return _LINE_JP_RE.sub('', line).strip()

        async def _llm_producer():
            nonlocal full_content
            sentence_buf = ""
            emitted_text = ""
            current_jp_text = ""
            try:
                async for text_chunk in self._stream_tokens(messages, max_tokens=2048, mode=mode):
                    if not text_chunk:
                        continue

                    full_content += text_chunk

                    visible = re.sub(r'<think>.*?</think>', '', full_content, flags=re.DOTALL)
                    visible = re.sub(r'<think>.*', '', visible, flags=re.DOTALL)
                    visible = re.sub(r'\|\|\|DATA.*', '', visible, flags=re.DOTALL)
                    visible = re.sub(r'\[KONTEKS\s*WIKI\s*NEO4J\](?:.*?\n)?', '', visible, flags=re.IGNORECASE)
                    visible = re.sub(r'\[konteks\s*wiki\s*neo4j\s*\](?:.*?\n)?', '', visible, flags=re.IGNORECASE)

                    new_text = visible[len(emitted_text):]
                    if not new_text:
                        continue

                    sentence_buf += new_text
                    emitted_text += new_text
                    # Proses baris-per-baris saat ada newline
                    while '\n' in sentence_buf:
                        line, sentence_buf = sentence_buf.split('\n', 1)
                        line_stripped = line.strip()

                        if mode in _SPEAKING_MODES:
                            if line.strip():
                                task = asyncio.create_task(_tts_worker(line + '\n'))
                                await audio_tasks_queue.put(task)
                            else:
                                await audio_tasks_queue.put({
                                    "type": "sentence",
                                    "content": line + '\n',
                                    "audio_b64": None,
                                })
                        else:
                            task = asyncio.create_task(_tts_worker(line + '\n'))
                            await audio_tasks_queue.put(task)

                    # Flush buffer tanpa newline (mode non-speaking)
                    if mode not in _SPEAKING_MODES:
                        stripped = sentence_buf.strip()
                        should_flush = (
                            _PHRASE_END.search(sentence_buf)
                            or (len(stripped) >= 60 and ' ' in stripped)
                        )
                        if should_flush:
                            if len(stripped) >= 60 and ' ' in stripped and not _PHRASE_END.search(sentence_buf):
                                last_space = sentence_buf.rfind(' ')
                                if last_space > 0:
                                    to_flush = sentence_buf[:last_space + 1]
                                    sentence_buf = sentence_buf[last_space + 1:]
                                else:
                                    to_flush = sentence_buf
                                    sentence_buf = ""
                            else:
                                to_flush = sentence_buf
                                sentence_buf = ""
                            task = asyncio.create_task(_tts_worker(to_flush))
                            await audio_tasks_queue.put(task)

                if sentence_buf and sentence_buf.strip():
                    task = asyncio.create_task(_tts_worker(sentence_buf))
                    await audio_tasks_queue.put(task)

            except Exception as e:
                logger.error(f"[WS] LLM producer error: {e}")
            finally:
                await audio_tasks_queue.put(None)

        producer_task = asyncio.create_task(_llm_producer())
        consumer_task = asyncio.create_task(_order_consumer())

        try:
            while True:
                event = await output_queue.get()
                if event is None:
                    break
                yield event

            await asyncio.gather(producer_task, consumer_task)

            m = _DATA_BLOCK.search(full_content)
            if m:
                asyncio.create_task(
                    self._process_db_updates(student_id, m.group(1).strip())
                )

            visible_final = re.sub(r'<think>.*?</think>', '', full_content, flags=re.DOTALL).strip()
            visible_final = re.sub(r'\|\|\|DATA.*?DATA\|\|\|', '', visible_final, flags=re.DOTALL).strip()
            visible_final = re.sub(r'\[KONTEKS\s*WIKI\s*NEO4J\](?:.*?\n)?', '', visible_final, flags=re.IGNORECASE).strip()
            visible_final = re.sub(r'\[konteks\s*wiki\s*neo4j\s*\](?:.*?\n)?', '', visible_final, flags=re.IGNORECASE).strip()

            if student_id != "default_user" and full_content:
                await SupabaseService.save_chat_log(student_id, "assistant", visible_final, mode)

            if mode == "speaking":
                try:
                    user_trans = await self.translate_and_romaji_user_llm(query, is_query=True)
                    yield {
                        "type": "user_translation",
                        "jp": user_trans["jp"],
                        "rom": user_trans["rom"],
                        "id": user_trans["id"]
                    }
                except Exception as e:
                    logger.error(f"[Background User Translate] failed: {e}")

                try:
                    alisa_trans = await self.translate_and_romaji_user_llm(visible_final, is_query=False)
                    yield {
                        "type": "assistant_translation",
                        "jp": alisa_trans["jp"],
                        "rom": alisa_trans["rom"],
                        "id": alisa_trans["id"]
                    }
                except Exception as e:
                    logger.error(f"[Background Alisa Translate] failed: {e}")

                grammar_check = validate_grammar_correction(full_content, grammar_data, query)
                yield {"type": "done", "grammar_check": grammar_check}
            else:
                # Post-retrieval RAG: enrich data berdasarkan konten respons LLM
                if self.graph and full_content:
                    try:
                        resp_tokens = await _tokenize_async(full_content)
                        if resp_tokens:
                            post_ctx = await self.graph.get_full_context(resp_tokens, student_id)
                            for g in post_ctx.get("grammar", []):
                                if not any(x.get("id") == g.get("id") for x in grammar_data):
                                    grammar_data.append(g)
                            for v in post_ctx.get("vocab", []):
                                if not any(x.get("id") == v.get("id") for x in vocab_data):
                                    vocab_data.append(v)
                            for k in post_ctx.get("kanji", []):
                                if not any(x.get("id") == k.get("id") for x in kanji_data):
                                    kanji_data.append(k)
                    except Exception as e:
                        logger.warning(f"Post-retrieval RAG lookup failed: {e}")

                accuracy = validate_response(full_content, vocab_data, grammar_data, query, kanji_data)
                yield {"type": "done", "accuracy": accuracy}
        finally:
            if not producer_task.done():
                producer_task.cancel()
            if not consumer_task.done():
                consumer_task.cancel()
            try:
                await asyncio.gather(producer_task, consumer_task, return_exceptions=True)
            except Exception:
                pass

    async def _process_db_updates(self, student_id: str, data_str: str):
        try:
            await asyncio.sleep(0.5)
            updates = json.loads(data_str).get("database_updates", {})
            await DBOrchestrator(self.graph).process_sync_event(student_id, updates)
            logger.info(f"DB update ok for {student_id}")
        except Exception as e:
            logger.error(f"DB update gagal: {e} | raw: {data_str}")

    async def generate_quest_json(self, student_id: str, level: str = "N5") -> dict:
        prompt = (
            f"Buat 10 soal Bahasa Jepang level {level} dalam JSON murni.\n"
            "Format:\n"
            "{\"questions\":[{\"id\":1,\"type\":\"mcq\",\"question\":\"...\",\"options\":[\"A\",\"B\",\"C\",\"D\"],\"correct\":0,\"explanation\":\"...\"}]}\n"
            "Soal 1-6 tipe mcq, soal 7-10 tipe fill (tanpa options, tambahkan \"correct\":\"<jawaban>\").\n"
            "HANYA cetak JSON, tanpa teks lain."
        )
        try:
            if _is_remote_provider():
                content = await _call_modal_chat(
                    [{"role": "user", "content": prompt}],
                    max_tokens=1024,
                    temperature=0.3,
                )
            else:
                model = await get_llama_model_async()
                async with _model_lock:
                    resp  = await asyncio.to_thread(
                        model.create_chat_completion,
                        messages    = [{"role": "user", "content": prompt}],
                        max_tokens  = 1024,
                        temperature = 0.3,
                        stop        = ["<|im_end|>", "<|eot_id|>"],
                    )
                content = resp["choices"][0]["message"]["content"]
            content = content.replace("```json", "").replace("```", "").strip()
            return json.loads(content)
        except Exception as e:
            logger.error(f"Quest gen error: {e}")

        return {"questions": [
            {"id": 1, "type": "mcq", "question": "Kanji untuk 'Api'?", "options": ["水","火","木","金"], "correct": 1, "explanation": "火 (hi) = Api"},
            {"id": 2, "type": "mcq", "question": "Arti 'Arigatou'?", "options": ["Selamat tinggal","Maaf","Terima kasih","Permisi"], "correct": 2, "explanation": "Arigatou = Terima kasih"},
            {"id": 3, "type": "mcq", "question": "Partikel penanda subjek?", "options": ["を","に","は","で"], "correct": 2, "explanation": "は (wa) = penanda topik/subjek"},
            {"id": 4, "type": "mcq", "question": "Angka 3 dalam bahasa Jepang?", "options": ["Ichi","Ni","San","Yon"], "correct": 2, "explanation": "San (三) = 3"},
            {"id": 5, "type": "mcq", "question": "Arti 'Sensei'?", "options": ["Murid","Sekolah","Guru","Kelas"], "correct": 2, "explanation": "先生 = Guru"},
            {"id": 6, "type": "mcq", "question": "Kanji untuk 'Air'?", "options": ["火","木","水","金"], "correct": 2, "explanation": "水 (mizu) = Air"},
            {"id": 7, "type": "fill", "question": "Romaji dari 'か'?", "correct": "ka", "explanation": "か = ka"},
            {"id": 8, "type": "fill", "question": "Partikel tempat: Gakkou ___ benkyou shimasu.", "correct": "de", "explanation": "で = partikel tempat aktivitas"},
            {"id": 9, "type": "fill", "question": "Romaji dari 'す'?", "correct": "su", "explanation": "す = su"},
            {"id": 10, "type": "fill", "question": "'Saya' dalam bahasa Jepang (romaji)?", "correct": "watashi", "explanation": "私 = watashi"},
        ]}

    async def _get_quest_kg_context(self, node_id: str) -> str:
        """
        Ambil konteks KG untuk koreksi quest.
        Resolve frontend node_id -> Neo4j grammar_id, lalu query data lengkap.
        """
        if not self.graph or not node_id:
            return ""

        from api.chat_router import FRONTEND_TO_NEO4J_MAP
        neo4j_id = FRONTEND_TO_NEO4J_MAP.get(node_id, node_id)

        try:
            data = await asyncio.to_thread(
                self.graph.get_quest_correction_context, neo4j_id
            )
            if not data or not data.get("id"):
                return ""

            lines = [f"Grammar: {data['name']} [{data.get('level', 'N5')}]"]

            rules = [r for r in data.get("rules", []) if r]
            if rules:
                lines.append(f"Aturan: {' | '.join(rules)}")

            errors = [e for e in data.get("common_errors", []) if e]
            if errors:
                lines.append(f"Kesalahan Umum: {' | '.join(errors)}")

            examples = [e for e in data.get("examples", []) if e.get("text")]
            for ex in examples[:2]:
                lines.append(
                    f"Contoh: {ex['text']}"
                    f" ({ex.get('romaji', '')})"
                    f" = {ex.get('meaning', '')}"
                )

            return "\n".join(lines)
        except Exception as e:
            logger.warning(f"[Quest KG] Gagal ambil konteks: {e}")
            return ""

    async def get_correction_feedback(
        self,
        question: str,
        user_answer: str,
        correct_answer: str,
        grammar_focus: str = None,
        question_type: str = None,
        hint: str = None,
        options: list[str] = None,
        node_id: str = None
    ) -> dict:
        kg_context = await self._get_quest_kg_context(node_id)

        lines = []
        if grammar_focus:
            lines.append(f"Topik: {grammar_focus}")
        lines.append(f"Soal: {question}")
        if question_type == "mcq" and options:
            lines.append(f"Pilihan: {' | '.join(options)}")
        lines.append(f"Jawaban Siswa: {user_answer}")
        lines.append(f"Jawaban Benar: {correct_answer}")

        if kg_context:
            lines.append(f"\n[KONTEKS KG]\n{kg_context}")

        if hint:
            lines.append(f"Petunjuk: {hint}")

        lines.append("\nJelaskan kesalahan siswa secara singkat menggunakan data di atas.")
        prompt = "\n".join(lines)

        try:
            if _is_remote_provider():
                feedback = await _call_modal_chat(
                    [{"role": "system", "content": _QUEST_FEEDBACK_PROMPT}, {"role": "user", "content": prompt}],
                    max_tokens=120,
                    temperature=0.5,
                )
                audio_filename = await self._tts(feedback)
                return {"feedback": feedback, "audio_url": audio_filename}
            if _active_provider == "hf_cloud":
                from huggingface_hub import InferenceClient
                client = InferenceClient(model=_hf_model_repo, token=_hf_token)
                messages = [
                    {"role": "system", "content": _QUEST_FEEDBACK_PROMPT},
                    {"role": "user", "content": prompt}
                ]
                extra_body = None
                if "qwen3" in _hf_model_repo.lower():
                    extra_body = {"chat_template_kwargs": {"enable_thinking": False}}

                def run_chat():
                    kwargs = {
                        "messages": messages,
                        "max_tokens": 120,
                    }
                    if extra_body:
                        kwargs["extra_body"] = extra_body
                    return client.chat_completion(**kwargs)
                resp = await asyncio.to_thread(run_chat)
                feedback = resp.choices[0].message.content if resp.choices else ""
                audio_filename = await self._tts(feedback)
                return {"feedback": feedback, "audio_url": audio_filename}

            model = await get_llama_model_async()
            async with _model_lock:
                resp = await asyncio.to_thread(
                    model.create_chat_completion,
                    messages    = [{"role": "system", "content": _QUEST_FEEDBACK_PROMPT}, {"role": "user", "content": prompt}],
                    max_tokens  = 120,
                    temperature = 0.5,
                    stop        = ["<|im_end|>", "<|eot_id|>"],
                )
            feedback = resp["choices"][0]["message"]["content"]
            audio_filename = await self._tts(feedback)
            return {"feedback": feedback, "audio_url": audio_filename}
        except Exception as e:
            logger.error(f"Feedback error: {e}")
            return {"feedback": f"Maaf, gagal membuat feedback: {e}", "audio_url": None}


    async def stream_pure_response(
        self,
        query: str,
        history: list[dict] = None,
    ) -> AsyncGenerator[str, None]:
        """
        Pure Chat Completion (CCP Mode) - murni streaming respon model
        tanpa Neo4j RAG, tanpa DB logging, tanpa TTS.
        Mendukung provider: local (Llama.cpp) dan hf_cloud (HuggingFace Inference API).
        """
        messages = [
            {"role": "system", "content": "Kamu adalah Alisa, tutor Bahasa Jepang virtual yang ramah. Jawab pertanyaan user dengan ringkas dan jelas."}
        ]
        if history:
            for h in history:
                role = "assistant" if h.get("role") in ("tutor", "assistant") else "user"
                messages.append({"role": role, "content": h.get("content", "")})
        messages.append({"role": "user", "content": query})

        try:
            async for token in self._stream_tokens(messages, max_tokens=1024):
                if token:
                    yield f"data: {json.dumps({'content': token})}\n\n"
        except Exception as e:
            logger.error(f"Pure stream error: {e}")
            yield f"data: {json.dumps({'content': f'⚠️ Error: {str(e)}'})}\n\n"