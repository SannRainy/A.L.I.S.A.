"""
Post-deploy live verification script for A.L.I.S.A. Modal GPU Service.

Usage:
  set MODAL_API_URL=https://<workspace>--alisa-gpu-inference-alisagpuservice-web.modal.run
  set MODAL_API_KEY=<your_secret_key>
  python modal/verify_modal.py
"""

import os
import sys
import wave
import io
import httpx

MODAL_URL = os.environ.get("MODAL_API_URL", "").strip().rstrip("/")
MODAL_KEY = os.environ.get("MODAL_API_KEY", "").strip()

if not MODAL_URL:
    print("ERROR: Set MODAL_API_URL environment variable first.")
    sys.exit(1)

HEADERS = {"Authorization": f"Bearer {MODAL_KEY}"} if MODAL_KEY else {}


def main():
    with httpx.Client(timeout=180.0) as client:
        # 1. Health check
        r = client.get(f"{MODAL_URL}/health")
        print("[1/6] /health:", r.status_code, r.json())
        assert r.status_code == 200

        # 2. Fail-closed Auth check
        r_unauth = client.post(
            f"{MODAL_URL}/v1/keywords",
            json={"text": "test"},
            headers={"Authorization": "Bearer invalid-token"},
        )
        print("[2/6] Auth rejection:", r_unauth.status_code)
        assert r_unauth.status_code in (401, 503)

        # 3. Non-streaming LLM
        r_llm = client.post(
            f"{MODAL_URL}/v1/chat/completions",
            json={"messages": [{"role": "user", "content": "Say konnichiwa"}], "max_tokens": 32, "stream": False},
            headers=HEADERS,
        )
        print("[3/6] LLM non-stream:", r_llm.status_code, r_llm.text[:120])

        # 4. Streaming LLM
        with client.stream(
            "POST",
            f"{MODAL_URL}/v1/chat/completions",
            json={"messages": [{"role": "user", "content": "Say arigatou"}], "max_tokens": 32, "stream": True},
            headers=HEADERS,
        ) as r_stream:
            chunks = [line for line in r_stream.iter_lines() if line.startswith("data: ")]
            print("[4/6] LLM stream chunks:", len(chunks))

        # 5. Keyword extraction
        r_kw = client.post(
            f"{MODAL_URL}/v1/keywords",
            json={"text": "belajar partikel wa dan ga dalam bahasa jepang", "top_n": 5},
            headers=HEADERS,
        )
        print("[5/6] Keywords:", r_kw.status_code, r_kw.text)

        # 6. TTS (Style-Bert-VITS2)
        r_tts = client.post(
            f"{MODAL_URL}/v1/tts",
            json={"text": "こんにちは、アリサです。", "language": "JP"},
            headers=HEADERS,
        )
        print("[6/6] TTS:", r_tts.status_code, "bytes=", len(r_tts.content))
        if r_tts.status_code == 200:
            assert r_tts.content[:4] == b"RIFF", "Response is not a valid WAV file!"
            with wave.open(io.BytesIO(r_tts.content), "rb") as wf:
                print(f"      WAV valid: {wf.getframerate()} Hz, {wf.getnframes()} frames")


if __name__ == "__main__":
    main()
