<script>
    import { questLevels, checkLocalPrerequisites } from '../lib/data/quest_n5_dataset.js';
    import QuestMap from './QuestMap.svelte';
    import QuestEngine from './QuestEngine.svelte';
    import QuestResult from './QuestResult.svelte';
    import KanjiStudyMode from './KanjiStudyMode.svelte';
    import ExamEngine from './ExamEngine.svelte';
    import PlacementTest from './PlacementTest.svelte';
    import SRSReview from './SRSReview.svelte';
    import { user } from "../stores/auth_store";
    import { profile, fetchFullProfile } from "../stores/profile_store";
    import { onMount } from "svelte";
    import { getApiBaseUrl } from "../lib/api_config";

    export let vrmController = null;

    let currentState = "map"; // 'map', 'quiz', 'result', 'kanji_dojo', 'exam_dojo', 'placement_test', 'srs_dojo'
    let activeExamBatchId = "exam_1"; // Batch ujian yang aktif
    let activeLevelData = null;
    let quizResultsData = null;

    onMount(() => {
        if (typeof window !== "undefined") {
            const savedState = localStorage.getItem("tvjp_quest_state");
            const savedLevel = localStorage.getItem("tvjp_quest_level");
            const savedResults = localStorage.getItem("tvjp_quest_results");
            if (savedState) currentState = savedState;
            if (savedLevel) activeLevelData = JSON.parse(savedLevel);
            if (savedResults) quizResultsData = JSON.parse(savedResults);
        }
    });

    function saveQuestState() {
        if (typeof window !== "undefined") {
            localStorage.setItem("tvjp_quest_state", currentState);
            if (activeLevelData) {
                localStorage.setItem("tvjp_quest_level", JSON.stringify(activeLevelData));
            } else {
                localStorage.removeItem("tvjp_quest_level");
            }
            if (quizResultsData) {
                localStorage.setItem("tvjp_quest_results", JSON.stringify(quizResultsData));
            } else {
                localStorage.removeItem("tvjp_quest_results");
            }
        }
    }

    /**
     * Prerequisite Check — Hybrid Mode:
     * 1. Coba ambil mastered nodes dari backend KG
     * 2. Jika gagal, fallback ke local: cek dari profile store
     */
    async function getMasteredNodes(userId) {
        // Coba ambil dari backend KG
        try {
            const res = await fetch(`${getApiBaseUrl()}/api/v1/mastery/${userId}`, {
                signal: AbortSignal.timeout(3000) // timeout 3 detik
            });
            if (res.ok) {
                const data = await res.json();
                const backendNodes = data.mastered_nodes || [];
                const kgAvailable = data.kg_available !== false; // default true untuk backward compat

                // Jika backend KG tersedia DAN mengembalikan data, gunakan langsung
                if (kgAvailable && backendNodes.length > 0) {
                    return { source: 'backend', nodes: backendNodes };
                }

                // Jika KG tidak tersedia, atau backend mengembalikan kosong
                // tapi user sudah punya completed quests → fallback ke local
                const completedIds = $profile?.completed_quests?.map(q => q.level_id) || [];
                if (backendNodes.length === 0 && completedIds.length > 0) {
                    console.warn("Backend KG unavailable atau mastered_nodes kosong, fallback ke local profile");
                    // Fall through ke fallback lokal di bawah
                } else {
                    return { source: 'backend', nodes: backendNodes };
                }
            }
        } catch (e) {
            console.warn("KG backend tidak tersedia, fallback ke local profile:", e.message);
        }

        // Fallback: ambil dari completed_quests di profile store
        // Rekonstruksi node yang dikuasai berdasarkan level yang sudah selesai
        const completedIds = $profile?.completed_quests?.map(q => q.level_id) || [];
        const localMasteredNodes = [];
        for (const level of questLevels) {
            if (completedIds.includes(level.id)) {
                level.questions.forEach(q => {
                    if (!localMasteredNodes.includes(q.node_id)) {
                        localMasteredNodes.push(q.node_id);
                    }
                });
            }
        }
        return { source: 'local', nodes: localMasteredNodes };
    }

    async function handleStartLevel(levelId) {
        activeLevelData = questLevels.find(l => l.id === levelId);
        if (!activeLevelData) return;

        // Cek prerequisite sebelum memulai level: level sebelumnya harus diselesaikan dengan nilai >= 90
        const currentLevelIndex = questLevels.findIndex(l => l.id === levelId);
        if (currentLevelIndex > 0) {
            const prevLevel = questLevels[currentLevelIndex - 1];
            const completedQuests = $profile?.completed_quests || [];
            const hasPassedPrev = completedQuests.some(q => q.level_id === prevLevel.id && q.score >= 90);

            if (!hasPassedPrev) {
                prerequisiteAlert = {
                    show: true,
                    levelTitle: activeLevelData.title,
                    prevLevelTitle: prevLevel.title,
                    requiredScore: 90
                };
                activeLevelData = null;
                saveQuestState();
                return;
            }
        }

        prerequisiteAlert = { show: false };
        currentState = "quiz";
        saveQuestState();
    }

    // Alert state untuk prerequisite tidak terpenuhi
    let prerequisiteAlert = { show: false };

    async function handleQuizFinish(results) {
        quizResultsData = results;
        currentState = "result";
        saveQuestState();

        // Submit score ke backend
        if ($user && activeLevelData) {
            try {
                await fetch(`${getApiBaseUrl()}/api/v1/quest/submit`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        user_id: $user.id,
                        level_id: activeLevelData.id,
                        score: results.score,
                        session_stats: results.sessionStats || {}
                    })
                });
                // Refresh profile stats
                fetchFullProfile($user.id);
            } catch (e) {
                console.error("Failed to save quest score", e);
            }
        }
    }

    function handleBackToMap() {
        currentState = "map";
        activeLevelData = null;
        prerequisiteAlert = { show: false };
        saveQuestState();
    }

    function handleOpenKanjiDojo() {
        currentState = "kanji_dojo";
        saveQuestState();
    }

    function handleOpenExamDojo(batchId = "exam_1") {
        activeExamBatchId = batchId;
        currentState = "exam_dojo";
        saveQuestState();
    }

    function handleOpenPlacementTest() {
        currentState = "placement_test";
        saveQuestState();
    }

    async function handlePlacementFinish() {
        currentState = "map";
        saveQuestState();
        if ($user) {
            await fetchFullProfile($user.id);
        }
    }

    function handleOpenSrsDojo() {
        currentState = "srs_dojo";
        saveQuestState();
    }

    async function handleSrsFinish() {
        currentState = "map";
        saveQuestState();
        if ($user) {
            await fetchFullProfile($user.id);
        }
    }

    async function handleExamFinish(results) {
        // Exam mode: kembali ke map setelah review (review ada di dalam ExamEngine)
        // Score sudah disubmit dari dalam ExamEngine.svelte
        if ($user) {
            fetchFullProfile($user.id);
        }
    }
</script>

<div class="quest-container w-full h-full relative">
    {#if currentState === "map"}
        <QuestMap
            levels={questLevels}
            onStart={handleStartLevel}
            {prerequisiteAlert}
            on:dismissAlert={() => prerequisiteAlert = { show: false }}
            on:openKanjiDojo={handleOpenKanjiDojo}
            on:openExamDojo={(e) => handleOpenExamDojo(e.detail?.batchId || 'exam_1')}
            on:openPlacementTest={handleOpenPlacementTest}
            on:openSrsDojo={handleOpenSrsDojo}
        />

    {:else if currentState === "quiz"}
        <QuestEngine
            {vrmController}
            levelData={activeLevelData}
            onFinish={handleQuizFinish}
            onQuit={handleBackToMap}
        />

    {:else if currentState === "result"}
        <QuestResult
            results={quizResultsData}
            levelData={activeLevelData}
            onContinue={handleBackToMap}
        />

    {:else if currentState === "kanji_dojo"}
        <KanjiStudyMode
            {vrmController}
            onBack={handleBackToMap}
        />

    {:else if currentState === "exam_dojo"}
        <ExamEngine
            batchId={activeExamBatchId}
            onFinish={handleExamFinish}
            onQuit={handleBackToMap}
        />

    {:else if currentState === "placement_test"}
        <PlacementTest
            onFinish={handlePlacementFinish}
            onQuit={handleBackToMap}
        />

    {:else if currentState === "srs_dojo"}
        <SRSReview
            onFinish={handleSrsFinish}
            onQuit={handleBackToMap}
        />
    {/if}
</div>
