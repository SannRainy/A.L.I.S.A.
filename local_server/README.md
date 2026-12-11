# A.L.I.S.A. Local AI Server

Local-Online AI Architecture: seluruh inference (Qwen LLM, Style-Bert-VITS2 TTS,
Whisper STT) berjalan di komputer Windows lokal dan diekspos ke backend Render
melalui **Cloudflare Tunnel** — tanpa membuka port publik secara langsung.

## Arsitektur

```
[Vercel Frontend] ──> [Render Backend /api/v1/*]
                            │  AI_PROVIDER=local_online
                            │  LOCAL_AI_URL=https://xxx.trycloudflare.com
                            ▼
                     [Cloudflare Tunnel]  (cloudflared, no open ports)
                            │
                            ▼
              [Local AI Server :8100]  (local_server/main.py)
                 ├── Qwen3-4B GGUF  → llama.cpp (CPU/GPU lokal)
                 ├── Kotoba-Whisper → faster-whisper (CPU/GPU lokal)
                 ├── KeyBERT        → keywords (opsional)
                 └── /v1/tts        → proxy ke SBV2 http://127.0.0.1:5050
```

## Setup

1. **Install dependencies** (gunakan venv backend yang sudah ada):
   ```bat
   venv-backend\Scripts\pip install -r local_server\requirements.txt
   ```
   Untuk GPU NVIDIA, install `llama-cpp-python` build CUDA dan `faster-whisper`
   (otomatis pakai CUDA bila tersedia).

2. **Jalankan Style-Bert-VITS2** seperti biasa (`Style-Bert-VITS2\App.bat`),
   pastikan aktif di `http://127.0.0.1:5050`.

3. **Set environment variables** (lihat `local_server/.env.example` atau
   edit langsung di `start_local_server.bat`):
   - `LOCAL_AI_API_KEY` — token Bearer, **samakan** dengan env Render
   - `ALISA_BACKEND_URL` — URL backend Render (untuk heartbeat)

4. **Jalankan** `local_server\start_local_server.bat`
   - Local AI Server jalan di `:8100`
   - `cloudflared tunnel --url http://localhost:8100` memberi URL publik
     `https://<random>.trycloudflare.com`

5. **Di Render** set env vars:
   ```
   AI_PROVIDER=local_online
   LOCAL_AI_URL=https://<random>.trycloudflare.com
   LOCAL_AI_API_KEY=<token yang sama>
   ```

6. **Verifikasi**: `GET https://<tunnel>/health` harus mengembalikan
   `qwen.loaded`, `whisper.loaded`, dan `sbv2.reachable` = true.
   Dashboard menampilkan status di header chat; backend juga menerima
   heartbeat POST ke `/api/v1/ai/heartbeat` tiap 60 detik.

## URL Fix (Named Tunnel) — direkomendasikan

Quick tunnel (`trycloudflare.com`) URL-nya **berubah setiap restart**.
Untuk URL permanen (set `LOCAL_AI_URL` di Render cukup sekali), gunakan
**named tunnel** — butuh domain yang sudah ada di Cloudflare (gratis).

```bat
cloudflared tunnel login
cloudflared tunnel create alisa-local
cloudflared tunnel route dns alisa-local alisa-ai.domainkamu.com
cloudflared tunnel run alisa-local
```

Lalu salin `cloudflared-config.example.yml` → `%USERPROFILE%\.cloudflared\config.yml`,
ganti `<TUNNEL_ID>` dan `<DOMAIN>`. Detail ada di file contoh tersebut.
Set `LOCAL_AI_URL=https://alisa-ai.domainkamu.com` di Render — tidak perlu diubah lagi.

Opsional: `cloudflared service install` agar tunnel auto-start saat boot Windows.

## Catatan

- Jika Local AI Server offline, backend mengembalikan status
  "AI unavailable" — **tidak ada cloud fallback**.
