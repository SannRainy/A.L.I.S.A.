"""
A.L.I.S.A. Modal GPU Service
============================
Menjalankan seluruh workload AI & GPU secara on-demand (scale-to-zero):
  - LLM Inference: Qwen3-4B-Instruct (llama-cpp-python CUDA)
  - STT: Kotoba-Whisper v1.0 Faster (faster-whisper CUDA)
  - TTS: Style-Bert-VITS2 (in-process GPU inference dari /models/sbv2)
  - Keyword Extraction: KeyBERT + paraphrase-MiniLM-L3-v2

Deploy dari root repo TVJP:
  modal deploy modal/app.py
"""

import os
import io
import json
import tempfile
from pathlib import Path
from typing import Optional

import modal

APP_NAME = "alisa-gpu-inference"
MODEL_VOLUME_NAME = "alisa-models-vol"

app = modal.App(APP_NAME)
models_vol = modal.Volume.from_name(MODEL_VOLUME_NAME, create_if_missing=True)

image = (
    modal.Image.from_registry("nvidia/cuda:12.1.1-cudnn8-runtime-ubuntu22.04", add_python="3.11")
    .apt_install("ffmpeg", "libsndfile1", "git", "build-essential", "cmake")
    .pip_install_from_requirements("modal/requirements.txt")
    .add_local_dir("Style-Bert-VITS2/style_bert_vits2", remote_path="/root/style_bert_vits2")
)

# Secret wajib di Modal: `alisa-secrets` berisi MODAL_API_KEY (dan opsional HF_TOKEN)
alisa_secret = modal.Secret.from_name("alisa-secrets")


def _verify_auth(authorization: Optional[str]):
    """Fail-closed Bearer authentication."""
    from fastapi import HTTPException

    expected = os.environ.get("MODAL_API_KEY", "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="MODAL_API_KEY belum dikonfigurasi di Modal Secret (alisa-secrets).",
        )
    if not authorization or authorization != f"Bearer {expected}":
        raise HTTPException(status_code=401, detail="Unauthorized Modal API key")


@app.cls(
    image=image,
    gpu="T4",
    volumes={"/models": models_vol},
    secrets=[alisa_secret],
    scaledown_window=120,
    timeout=300,
)
class AlisaGPUService:
    @modal.enter()
    def load_models(self):
        import sys
        if "/root" not in sys.path:
            sys.path.insert(0, "/root")

        self.llm = None
        self.whisper = None
        self.kw_model = None
        self.sbv2_models = []

        # 1. Preload Llama.cpp GGUF dari Volume /models (isolated)
        gguf_path = os.environ.get("GGUF_MODEL_PATH", "/models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf")
        if os.path.exists(gguf_path):
            try:
                from llama_cpp import Llama
                self.llm = Llama(
                    model_path=gguf_path,
                    n_gpu_layers=-1,
                    n_ctx=4096,
                    n_batch=512,
                    verbose=False,
                )
                print(f"[Modal] LLM loaded: {gguf_path}")
            except Exception as e:
                print(f"[Modal] LLM load failed: {e}")

        # 2. Preload Kotoba-Whisper (isolated)
        whisper_dir = os.environ.get("WHISPER_MODEL_DIR", "/models/kotoba-whisper-v1.0-faster")
        whisper_src = whisper_dir if os.path.isdir(whisper_dir) else "kotoba-tech/kotoba-whisper-v1.0-faster"
        try:
            from faster_whisper import WhisperModel
            self.whisper = WhisperModel(whisper_src, device="cuda", compute_type="float16")
            print(f"[Modal] Whisper loaded: {whisper_src}")
        except Exception as e:
            print(f"[Modal] Whisper load failed: {e}")

        # 3. KeyBERT (isolated)
        try:
            from keybert import KeyBERT
            from sentence_transformers import SentenceTransformer
            self.kw_model = KeyBERT(model=SentenceTransformer("paraphrase-MiniLM-L3-v2", device="cpu"))
            print("[Modal] KeyBERT loaded.")
        except Exception as e:
            print(f"[Modal] KeyBERT load failed: {e}")

        # 4. Style-Bert-VITS2 In-Process GPU Inference (isolated; tidak mengganggu LLM/STT jika gagal)
        sbv2_dir = Path(os.environ.get("SBV2_MODEL_DIR", "/models/sbv2"))
        if sbv2_dir.is_dir():
            try:
                import torch
                from style_bert_vits2.constants import Languages
                from style_bert_vits2.nlp import bert_models
                from style_bert_vits2.nlp.japanese import pyopenjtalk_worker as pyopenjtalk
                from style_bert_vits2.tts_model import TTSModel, TTSModelHolder
                from style_bert_vits2.utils import torch_device_to_onnx_providers

                device = "cuda" if torch.cuda.is_available() else "cpu"
                pyopenjtalk.initialize_worker()
                bert_models.load_model(Languages.JP, device_map=device)
                bert_models.load_tokenizer(Languages.JP)

                holder = TTSModelHolder(sbv2_dir, device, torch_device_to_onnx_providers(device))

                model_name = "Alisa_Voice"
                model_paths = holder.model_files_dict.get(model_name)

                if not model_paths:
                    raise FileNotFoundError(
                        f"Model {model_name} tidak ditemukan di {sbv2_dir}"
                    )

                model_dir = holder.root_dir / model_name

                tts_model = TTSModel(
                    model_path=model_paths[0],
                    config_path=model_dir / "config.json",
                    style_vec_path=model_dir / "style_vectors.npy",
                    device=holder.device,
                )

                tts_model.load()
                self.sbv2_models = [tts_model]

                print(f"[Modal] Style-Bert-VITS2 loaded: {model_name} on {device}.")
            except Exception as e:
                self.sbv2_models = []
                print(f"[Modal] Style-Bert-VITS2 load failed (LLM/STT tetap aktif): {e}")
        else:
            print(f"[Modal] SBV2 directory tidak ditemukan di {sbv2_dir} â€” /v1/tts nonaktif.")

    @modal.asgi_app()
    def web(self):
        from fastapi import FastAPI, Header, UploadFile, File, Form, HTTPException
        from fastapi.responses import StreamingResponse, Response
        from pydantic import BaseModel

        api = FastAPI(title="A.L.I.S.A. Modal GPU Inference")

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

        @api.get("/health")
        async def health():
            return {
                "status": "ok",
                "auth_configured": bool(os.environ.get("MODAL_API_KEY", "").strip()),
                "llm_loaded": self.llm is not None,
                "whisper_loaded": self.whisper is not None,
                "keybert_loaded": self.kw_model is not None,
                "sbv2_models_loaded": len(self.sbv2_models),
            }

        @api.post("/v1/chat/completions")
        async def chat_completions(req: ChatRequest, authorization: Optional[str] = Header(default=None)):
            _verify_auth(authorization)
            if self.llm is None:
                raise HTTPException(status_code=503, detail="GGUF LLM belum tersedia di /models volume")

            if req.stream:
                def event_stream():
                    stream = self.llm.create_chat_completion(
                        messages=req.messages,
                        max_tokens=req.max_tokens,
                        temperature=req.temperature,
                        top_p=req.top_p,
                        top_k=req.top_k,
                        repeat_penalty=req.repeat_penalty,
                        stop=["<|im_end|>", "<|eot_id|>"],
                        stream=True,
                    )
                    for chunk in stream:
                        delta = chunk["choices"][0].get("delta", {}).get("content", "")
                        if delta:
                            yield f"data: {json.dumps({'content': delta})}\n\n"
                    yield "data: [DONE]\n\n"

                return StreamingResponse(event_stream(), media_type="text/event-stream")

            resp = self.llm.create_chat_completion(
                messages=req.messages,
                max_tokens=req.max_tokens,
                temperature=req.temperature,
                top_p=req.top_p,
                top_k=req.top_k,
                repeat_penalty=req.repeat_penalty,
                stop=["<|im_end|>", "<|eot_id|>"],
                stream=False,
            )
            return {"content": resp["choices"][0]["message"]["content"]}

        @api.post("/v1/stt")
        async def transcribe(
            audio: UploadFile = File(...),
            language: str = Form(default="ja"),
            authorization: Optional[str] = Header(default=None),
        ):
            _verify_auth(authorization)
            if self.whisper is None:
                raise HTTPException(status_code=503, detail="Whisper model belum siap")

            raw = await audio.read()
            suffix = os.path.splitext(audio.filename or "input.webm")[1] or ".webm"
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                tmp.write(raw)
                tmp_path = tmp.name

            try:
                segments, info = self.whisper.transcribe(
                    tmp_path,
                    language=language,
                    beam_size=5,
                    initial_prompt="æ—¥æœ¬èªžã®ä¼šè©±ã§ã™ã€‚ã²ã‚‰ãŒãªã€ã‚«ã‚¿ã‚«ãƒŠã€æ¼¢å­—ã€‚",
                    vad_filter=True,
                    vad_parameters=dict(min_silence_duration_ms=500),
                )
                text = "".join(s.text for s in segments).strip()
                return {"text": text, "language": info.language}
            finally:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)

        @api.post("/v1/keywords")
        async def extract_keywords(req: KeywordRequest, authorization: Optional[str] = Header(default=None)):
            _verify_auth(authorization)
            if self.kw_model is None:
                raise HTTPException(status_code=503, detail="KeyBERT model belum siap")
            kws = self.kw_model.extract_keywords(
                req.text,
                top_n=req.top_n,
                keyphrase_ngram_range=(1, 2),
                stop_words=None,
                use_mmr=True,
                diversity=0.5,
            )
            return {"keywords": [k for k, s in kws if s >= 0.2]}

        @api.post("/v1/tts")
        async def synthesize_tts(req: TTSRequest, authorization: Optional[str] = Header(default=None)):
            _verify_auth(authorization)
            if not self.sbv2_models:
                raise HTTPException(status_code=503, detail="Model Style-Bert-VITS2 belum tersedia di /models/sbv2")
            if req.model_id < 0 or req.model_id >= len(self.sbv2_models):
                raise HTTPException(status_code=422, detail=f"model_id={req.model_id} tidak ditemukan")

            from scipy.io import wavfile

            tts_model = self.sbv2_models[req.model_id]
            auto_split_bool = req.auto_split if isinstance(req.auto_split, bool) else str(req.auto_split).lower() == "true"

            sr, audio = tts_model.infer(
                text=req.text,
                language=req.language,
                speaker_id=req.speaker_id,
                sdp_ratio=req.sdp_ratio,
                noise=req.noise,
                noise_w=req.noisew,
                length=req.length,
                line_split=auto_split_bool,
                split_interval=req.split_interval,
                style=req.style,
                style_weight=req.style_weight,
            )
            buf = io.BytesIO()
            wavfile.write(buf, sr, audio)
            return Response(content=buf.getvalue(), media_type="audio/wav")

        return api

