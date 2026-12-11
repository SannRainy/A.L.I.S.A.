from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path

_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    PROJECT_NAME: str = "A.L.I.S.A. (Adaptive Language Intelligent Symbolic Assistant)"

    # Neo4j
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USERNAME: str = ""
    NEO4J_PASSWORD: str = ""

    # Local LLM (Llama.cpp)
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "alisa-tutor:latest"
    UNSLOTH_MODEL_PATH: str = "models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
    UNSLOTH_MAX_SEQ_LENGTH: int = 4096

    # HuggingFace Cloud
    HF_TOKEN: str = ""
    HF_MODEL_REPO: str = "Qwen/Qwen3-4B-Instruct-2507"

    # Modal GPU Inference (Render -> Modal HTTP API)
    AI_PROVIDER: str = "auto"  # "auto" | "modal" | "local" | "hf_cloud"
    MODAL_API_URL: str = ""    # e.g. https://<workspace>--alisa-gpu-inference-alisagpuservice-web.modal.run
    MODAL_TTS_URL: str = ""    # optional override; defaults to <MODAL_API_URL>/v1/tts
    MODAL_API_KEY: str = ""    # optional Bearer token matching Modal Secret

    # Local-Online AI Server (Windows lokal via Cloudflare Tunnel)
    # Render backend mengirim seluruh inference (Qwen/SBV2/Whisper) ke server ini.
    LOCAL_AI_URL: str = ""      # e.g. https://alisa-local.trycloudflare.com
    LOCAL_AI_API_KEY: str = ""  # Bearer token yang sama dengan LOCAL_AI_API_KEY di local_server

    # Whisper STT — path ke model lokal.
    # Download sekali dengan: python backend/utils/download_whisper.py
    WHISPER_MODEL_PATH: str = "models/kotoba-whisper-v1.0-faster"

    # Supabase (mendukung format baru SUPABASE_SECRET_KEY / PUBLISHABLE_KEY maupun SUPABASE_KEY)
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""
    SUPABASE_SECRET_KEY: str = ""
    SUPABASE_PUBLISHABLE_KEY: str = ""
    SUPABASE_JWKS_URL: str = ""

    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
