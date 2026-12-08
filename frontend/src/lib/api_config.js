import { browser } from '$app/environment';

/**
 * Determine whether the app is running in Portfolio Preview Mode
 * (no local Python FastAPI backend available, e.g. deployed on Vercel or ?preview=true).
 */
export function isPreviewMode() {
    if (import.meta.env.VITE_PREVIEW_MODE === 'true') return true;
    if (browser) {
        try {
            const params = new URLSearchParams(window.location.search);
            if (params.get('preview') === 'true') {
                sessionStorage.setItem('tvjp_force_preview', '1');
                return true;
            }
            if (params.get('preview') === 'false') {
                sessionStorage.removeItem('tvjp_force_preview');
            }
            if (sessionStorage.getItem('tvjp_force_preview') === '1') return true;
        } catch {
            // ignore
        }
        if (import.meta.env.VITE_API_URL) return false;
        const host = window.location.hostname;
        return host !== 'localhost' && host !== '127.0.0.1';
    }
    return !import.meta.env.VITE_API_URL;
}

/**
 * Base URL for REST API calls.
 * - Localhost dev (without preview): http://localhost:8000
 * - Custom VITE_API_URL: uses that URL
 * - Vercel / Preview Mode: '' (relative /api/v1/... handled by SvelteKit Serverless API)
 */
export function getApiBaseUrl() {
    if (isPreviewMode()) return '';
    const envUrl = import.meta.env.VITE_API_URL;
    if (envUrl) return envUrl.replace(/\/$/, '');
    if (browser) {
        const host = window.location.hostname;
        if (host === 'localhost' || host === '127.0.0.1') {
            return 'http://localhost:8000';
        }
    }
    return '';
}

/**
 * WebSocket URL for chat/voice. Returns null in Preview Mode so clients
 * automatically use the SSE / simulated AI streaming path instead of failing WS.
 */
export function getWsUrl() {
    if (isPreviewMode()) return null;
    const base = getApiBaseUrl();
    if (!base) return null;
    const wsBase = base.replace(/^http/i, 'ws');
    return `${wsBase}/api/v1/ws/chat`;
}

/**
 * Browser-native Japanese TTS fallback (Web Speech API) for Vercel Preview Mode,
 * driving VRM lip-sync via callbacks when Style-Bert-VITS2 backend is not running.
 */
export function speakJapaneseBrowser(text, { onStart, onEnd } = {}) {
    if (!browser || !('speechSynthesis' in window) || !text) {
        onEnd?.();
        return false;
    }
    try {
        window.speechSynthesis.cancel();
        // Strip markdown & romaji/indonesian explanations if mostly Japanese, or speak Japanese segments
        const jpMatches = text.match(/[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FAF\u3000-\u303F]+/g);
        const speakText = jpMatches && jpMatches.length > 0
            ? jpMatches.join('。')
            : text.replace(/[*_`#]/g, '').slice(0, 140);

        const utter = new SpeechSynthesisUtterance(speakText);
        utter.lang = 'ja-JP';
        utter.rate = 1.0;
        utter.pitch = 1.15;

        const voices = window.speechSynthesis.getVoices();
        const jpVoice = voices.find(v => v.lang.startsWith('ja'));
        if (jpVoice) utter.voice = jpVoice;

        utter.onstart = () => onStart?.();
        utter.onend = () => onEnd?.();
        utter.onerror = () => onEnd?.();

        onStart?.();
        window.speechSynthesis.speak(utter);
        return true;
    } catch {
        onEnd?.();
        return false;
    }
}
