<script>
    import { onMount, onDestroy } from "svelte";
    import { getApiBaseUrl, isPreviewMode } from "../lib/api_config";

    let status = null;
    let error = false;
    let timer = null;

    const LABELS = {
        agent: "Local Agent",
        qwen: "Qwen",
        sbv2: "SBV2",
        whisper: "Whisper",
    };

    function dotClass(state) {
        if (state === "ready" || state === "online") return "ai-dot ai-dot--ok";
        if (state === "loading") return "ai-dot ai-dot--warn";
        return "ai-dot ai-dot--off";
    }

    function itemState(key) {
        if (!status) return "unknown";
        if (key === "agent") return status.local_agent === "online" ? "online" : "offline";
        const svc = status[key];
        if (!svc) return "unknown";
        if (svc.status === "ready" || svc.status === "online") return "ready";
        if (svc.status === "loading") return "loading";
        return "offline";
    }

    async function refresh() {
        try {
            const res = await fetch(`${getApiBaseUrl()}/api/v1/ai/status`, {
                cache: "no-store",
            });
            if (!res.ok) throw new Error(String(res.status));
            status = await res.json();
            error = false;
        } catch {
            error = true;
            status = null;
        }
    }

    onMount(() => {
        if (isPreviewMode()) return;
        refresh();
        timer = setInterval(refresh, 15000);
    });

    onDestroy(() => {
        if (timer) clearInterval(timer);
    });
</script>

{#if !isPreviewMode() && status?.provider === "local_online"}
    <div
        class="ai-status-bar"
        title={status.ai_available === false
            ? "Layanan AI tidak tersedia — Local AI Server offline"
            : "Status Local AI Server"}
    >
        {#each Object.keys(LABELS) as key}
            <span class="ai-status-item" class:ai-status-item--off={error}>
                <span class={dotClass(error ? "offline" : itemState(key))}></span>
                <span class="ai-status-label">{LABELS[key]}</span>
            </span>
        {/each}
        <span
            class="ai-status-tag {status.ai_available ? 'ai-status-tag--ok' : 'ai-status-tag--off'}"
        >
            {status.ai_available ? "AI Online" : "AI Offline"}
        </span>
    </div>
{/if}

<style>
    .ai-status-bar {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 4px 10px;
        border-radius: 999px;
        background: rgba(15, 23, 42, 0.55);
        border: 1px solid rgba(148, 163, 184, 0.25);
        backdrop-filter: blur(6px);
    }
    .ai-status-item {
        display: inline-flex;
        align-items: center;
        gap: 5px;
    }
    .ai-status-label {
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 0.04em;
        color: #cbd5e1;
        text-transform: uppercase;
    }
    .ai-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        display: inline-block;
    }
    .ai-dot--ok {
        background: #22c55e;
        box-shadow: 0 0 6px #22c55e;
    }
    .ai-dot--warn {
        background: #f59e0b;
        box-shadow: 0 0 6px #f59e0b;
        animation: ai-pulse 1.2s ease-in-out infinite;
    }
    .ai-dot--off {
        background: #64748b;
    }
    .ai-status-tag {
        font-size: 9px;
        font-weight: 900;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        padding: 2px 8px;
        border-radius: 999px;
    }
    .ai-status-tag--ok {
        background: rgba(34, 197, 94, 0.15);
        color: #4ade80;
        border: 1px solid rgba(34, 197, 94, 0.4);
    }
    .ai-status-tag--off {
        background: rgba(239, 68, 68, 0.15);
        color: #f87171;
        border: 1px solid rgba(239, 68, 68, 0.4);
    }
    @keyframes ai-pulse {
        0%,
        100% {
            opacity: 1;
        }
        50% {
            opacity: 0.35;
        }
    }
</style>
