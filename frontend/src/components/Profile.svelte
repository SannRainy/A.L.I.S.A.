<script>
    import { profile } from "../stores/profile_store";
    import { tweened } from "svelte/motion";
    import { backOut } from "svelte/easing";
    import { fly, fade } from "svelte/transition";
    import RadarChart from "./RadarChart.svelte";
    import EquippedEmblems from "./EquippedEmblems.svelte";
    import { themeStore } from "../stores/theme_store";
    import { getApiBaseUrl } from "../lib/api_config";

    export let user;
    import { onMount } from "svelte";

    function toggleTheme() {
        themeStore.update((current) => (current === "dark" ? "light" : "dark"));
    }

    // ── Streak & Daily Goals State ──
    let streakCalendar = [];
    let dailyProgress = {
        activity: {
            study_minutes: 0,
            items_reviewed: 0,
            quests_completed: 0,
            xp_earned: 0,
        },
        goals: {
            vocab_target: 10,
            grammar_target: 2,
            review_target: 5,
            study_minutes_target: 15,
        },
        completion: {
            review_pct: 0,
            minutes_pct: 0,
            vocab_progress: 0,
            grammar_progress: 0,
            vocab_pct: 0,
            grammar_pct: 0,
        },
    };
    let dailyGoals = {
        vocab_target: 10,
        grammar_target: 2,
        review_target: 5,
        study_minutes_target: 15,
    };
    let loadingGoals = true;
    let loadingCalendar = true;

    // Daily Goals Modal Editing State
    let isEditingGoals = false;
    let editVocabTarget = 10;
    let editGrammarTarget = 2;
    let editReviewTarget = 5;
    let editStudyMinutesTarget = 15;
    let goalsError = "";
    let goalsLoading = false;

    async function loadStreakAndGoals() {
        if (!user || !user.id) return;
        try {
            // Load Today's Progress
            const progRes = await fetch(
                `${getApiBaseUrl()}/api/v1/daily-goals/progress/${user.id}`,
            );
            if (progRes.ok) {
                const data = await progRes.json();
                if (data.status === "success" && data.progress) {
                    dailyProgress = data.progress;
                    if (data.progress.goals) {
                        dailyGoals = { ...data.progress.goals };
                    }
                }
            }
        } catch (e) {
            console.error("Error fetching daily progress:", e);
        } finally {
            loadingGoals = false;
        }

        try {
            // Load Streak Calendar (90 days heatmap)
            const calRes = await fetch(
                `${getApiBaseUrl()}/api/v1/streak/calendar/${user.id}?days=90`,
            );
            if (calRes.ok) {
                const data = await calRes.json();
                if (data.status === "success" && data.calendar) {
                    streakCalendar = data.calendar;
                }
            }
        } catch (e) {
            console.error("Error fetching streak calendar:", e);
        } finally {
            loadingCalendar = false;
        }
    }

    onMount(() => {
        loadStreakAndGoals();
    });

    // Helper functions for calendar heatmap
    function getPast90Days() {
        const list = [];
        const today = new Date();
        for (let i = 89; i >= 0; i--) {
            const d = new Date();
            d.setDate(today.getDate() - i);
            const dateStr = d.toISOString().split("T")[0];
            list.push(dateStr);
        }
        return list;
    }

    function getCalendarGrid() {
        const list = getPast90Days();
        const firstDate = new Date(list[0]);
        const dayOfWeek = firstDate.getDay(); // 0 is Sunday, etc.

        // Pad the beginning with nulls so the columns align (Sunday is row 0, etc.)
        const paddedList = [...Array(dayOfWeek).fill(null), ...list];

        // Slice into weeks of 7 days
        const weeks = [];
        for (let i = 0; i < paddedList.length; i += 7) {
            weeks.push(paddedList.slice(i, i + 7));
        }
        return weeks;
    }

    function formatIndoDate(dateStr) {
        if (!dateStr) return "";
        const parts = dateStr.split("-");
        if (parts.length !== 3) return dateStr;
        const months = [
            "Jan",
            "Feb",
            "Mar",
            "Apr",
            "Mei",
            "Jun",
            "Jul",
            "Agt",
            "Sep",
            "Okt",
            "Nov",
            "Des",
        ];
        const day = parseInt(parts[2]);
        const month = months[parseInt(parts[1]) - 1];
        const year = parts[0];
        return `${day} ${month} ${year}`;
    }

    function startEditGoals() {
        editVocabTarget = dailyGoals.vocab_target;
        editGrammarTarget = dailyGoals.grammar_target;
        editReviewTarget = dailyGoals.review_target;
        editStudyMinutesTarget = dailyGoals.study_minutes_target;
        goalsError = "";
        isEditingGoals = true;
    }

    async function handleSaveGoals() {
        if (
            editVocabTarget < 1 ||
            editGrammarTarget < 1 ||
            editReviewTarget < 1 ||
            editStudyMinutesTarget < 1
        ) {
            goalsError = "Target harian minimal bernilai 1.";
            return;
        }
        goalsLoading = true;
        goalsError = "";
        try {
            const res = await fetch(
                `${getApiBaseUrl()}/api/v1/daily-goals/${user.id}`,
                {
                    method: "PUT",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        vocab_target: parseInt(editVocabTarget),
                        grammar_target: parseInt(editGrammarTarget),
                        review_target: parseInt(editReviewTarget),
                        study_minutes_target: parseInt(editStudyMinutesTarget),
                    }),
                },
            );
            if (!res.ok) throw new Error("Gagal menyimpan target.");

            // Re-fetch progress
            await loadStreakAndGoals();
            isEditingGoals = false;
        } catch (e) {
            goalsError = e.message || "Gagal memperbarui target harian.";
        } finally {
            goalsLoading = false;
        }
    }

    $: calendarMap = new Map(streakCalendar.map((c) => [c.study_date, c]));

    // ── Rank System (lebih granular, sesuai konteks skripsi Jepang) ──────────
    // Menggunakan sistem rank samurai yang lebih kaya untuk motivasi
    const RANKS = [
        {
            minLevel: 1,
            label: "Minarai",
            kanji: "見習い",
            color: "text-slate-400",
        },
        { minLevel: 3, label: "Ronin", kanji: "浪人", color: "text-amber-500" },
        { minLevel: 5, label: "Kenshi", kanji: "剣士", color: "text-blue-500" },
        {
            minLevel: 8,
            label: "Samurai",
            kanji: "侍",
            color: "text-indigo-500",
        },
        {
            minLevel: 10,
            label: "Shogun",
            kanji: "将軍",
            color: "text-fuchsia-500",
        },
    ];

    $: currentRank =
        [...RANKS].reverse().find((r) => $profile.level >= r.minLevel) ||
        RANKS[0];
    $: nextRank = RANKS[RANKS.findIndex((r) => r === currentRank) + 1] ?? null;

    // ── XP Progress Calculation ────────────────────────────────────────────
    // XP per level: level * 100 (misal level 3 → butuh 300 XP)
    $: xpForCurrentLevel = ($profile.level - 1) * 100;
    $: xpForNextLevel = $profile.level * 100;
    $: progressXp = Math.max(0, $profile.xp - xpForCurrentLevel);
    $: xpNeeded = xpForNextLevel - xpForCurrentLevel; // selalu 100

    const progressPercent = tweened(0, { duration: 1200, easing: backOut });
    $: progressPercent.set(Math.min((progressXp / xpNeeded) * 100, 100));

    // ── Stats Derived ──────────────────────────────────────────────────────
    $: kanjiPct = Math.round(
        ($profile.stats.kanji_mastered /
            Math.max($profile.stats.kanji_total, 1)) *
            100,
    );
    $: vocabPct = Math.round(
        ($profile.stats.vocab_learned /
            Math.max($profile.stats.vocab_total, 1)) *
            100,
    );
    $: grammarPct = Math.round(
        ($profile.stats.grammar_learned /
            Math.max($profile.stats.grammar_total, 1)) *
            100,
    );

    // ── Username Display ───────────────────────────────────────────────────
    $: username = user?.email?.split("@")[0] || "Player";
    $: avatarChar = username.substring(0, 1).toUpperCase();

    // ── Streak (placeholder — bisa disambung ke backend nanti) ────────────
    $: streakDays = $profile.streak_days ?? 1;

    // ── Quest Progress ─────────────────────────────────────────────────────
    $: completedQuestCount = $profile.completed_quests?.length ?? 0;
    $: totalQuestCount = 9;

    // ── Logout ─────────────────────────────────────────────────────────────
    async function handleLogout() {
        const { logout } = await import("../stores/auth_store");
        await logout();
        window.location.reload();
    }

    // ── Countries List ──
    const countries = [
        "Indonesia",
        "Jepang",
        "Malaysia",
        "Singapura",
        "Thailand",
        "Filipina",
        "Vietnam",
        "Brunei Darussalam",
        "Kamboja",
        "Laos",
        "Myanmar",
        "Timor Leste",
        "Afganistan",
        "Afrika Selatan",
        "Albania",
        "Aljazair",
        "Amerika Serikat",
        "Andorra",
        "Angola",
        "Antigua dan Barbuda",
        "Arab Saudi",
        "Argentina",
        "Armenia",
        "Australia",
        "Austria",
        "Azerbaijan",
        "Bahama",
        "Bahrain",
        "Bangladesh",
        "Barbados",
        "Belanda",
        "Belarus",
        "Belgia",
        "Belize",
        "Benin",
        "Bhutan",
        "Bolivia",
        "Bosnia dan Herzegovina",
        "Botswana",
        "Brasil",
        "Britania Raya",
        "Bulgaria",
        "Burkina Faso",
        "Burundi",
        "Ceko",
        "Chad",
        "Chili",
        "China",
        "Denmark",
        "Djibouti",
        "Dominika",
        "Ekuador",
        "El Salvador",
        "Eritrea",
        "Estonia",
        "Eswatini",
        "Ethiopia",
        "Fiji",
        "Finlandia",
        "Gabon",
        "Gambia",
        "Georgia",
        "Ghana",
        "Grenada",
        "Guatemala",
        "Guinea",
        "Guinea Khatulistiwa",
        "Guinea-Bissau",
        "Guyana",
        "Haiti",
        "Honduras",
        "Hong Kong",
        "Hongaria",
        "India",
        "Irak",
        "Iran",
        "Irlandia",
        "Islandia",
        "Israel",
        "Italia",
        "Jamaika",
        "Jerman",
        "Kamerun",
        "Kanada",
        "Kazakhstan",
        "Kenya",
        "Kepulauan Marshall",
        "Kepulauan Solomon",
        "Kirgistan",
        "Kiribati",
        "Kolombia",
        "Komoro",
        "Kongo",
        "Kosta Rika",
        "Kroasia",
        "Kuba",
        "Kuwait",
        "Latvia",
        "Lebanon",
        "Lesotho",
        "Liberia",
        "Libia",
        "Liechtenstein",
        "Lituania",
        "Luksemburg",
        "Madagaskar",
        "Makedonia Utara",
        "Maladewa",
        "Malawi",
        "Mali",
        "Malta",
        "Maroko",
        "Mauritania",
        "Mauritius",
        "Meksiko",
        "Mesir",
        "Mikronesia",
        "Moldova",
        "Monako",
        "Mongolia",
        "Montenegro",
        "Mozambik",
        "Namibia",
        "Nauru",
        "Nepal",
        "Niger",
        "Nigeria",
        "Nikaragua",
        "Norwegia",
        "Oman",
        "Pakistan",
        "Palau",
        "Panama",
        "Papua Nugini",
        "Paraguay",
        "Prancis",
        "Peru",
        "Polandia",
        "Portugal",
        "Qatar",
        "Rumania",
        "Rusia",
        "Rwanda",
        "Samoa",
        "San Marino",
        "Sao Tome dan Principe",
        "Selandia Baru",
        "Senegal",
        "Serbia",
        "Seychelles",
        "Siprus",
        "Slovakia",
        "Slovenia",
        "Somalia",
        "Spanyol",
        "Sri Lanka",
        "Sudan",
        "Sudan Selatan",
        "Suriname",
        "Swedia",
        "Swiss",
        "Suriah",
        "Taiwan",
        "Tajikistan",
        "Tanjung Verde",
        "Tanzania",
        "Togo",
        "Tonga",
        "Trinidad dan Tobago",
        "Tunisia",
        "Turki",
        "Turkmenistan",
        "Tuvalu",
        "Uganda",
        "Ukraina",
        "Uruguay",
        "Uzbekistan",
        "Vanuatu",
        "Vatikan",
        "Venezuela",
        "Yaman",
        "Yordania",
        "Yunani",
        "Zambia",
        "Zimbabwe",
    ];

    // ── Edit Profile State ──
    let isEditing = false;
    let editFullName = "";
    let editAge = "";
    let editGender = "prefer_not_to_say";
    let editCountry = "Indonesia";
    let editPurpose = "";
    let editLevel = "beginner";
    let editError = "";
    let editLoading = false;

    let countrySearchQuery = "";
    let showCountryDropdown = false;

    $: filteredCountries = countries.filter((c) =>
        c.toLowerCase().includes(countrySearchQuery.toLowerCase()),
    );

    $: {
        if (countries.includes(countrySearchQuery)) {
            editCountry = countrySearchQuery;
        }
    }

    function startEdit() {
        editFullName = $profile.full_name || "";
        editAge =
            $profile.age !== null && $profile.age !== undefined
                ? String($profile.age)
                : "";
        editGender = $profile.gender || "prefer_not_to_say";
        editCountry = $profile.country || "Indonesia";
        countrySearchQuery = editCountry;
        editPurpose = $profile.study_purpose || "";
        editLevel = $profile.japanese_level || "beginner";
        editError = "";
        isEditing = true;
    }

    async function handleSave() {
        if (!editFullName.trim()) {
            editError = "Nama lengkap wajib diisi.";
            return;
        }
        if (!countries.includes(editCountry)) {
            editError = "Harap pilih asal negara yang valid dari daftar.";
            return;
        }
        editLoading = true;
        editError = "";
        try {
            const { updateProfile } = await import("../stores/profile_store");
            await updateProfile(user.id, {
                full_name: editFullName,
                age: editAge ? parseInt(editAge) : null,
                gender: editGender,
                country: editCountry,
                study_purpose: editPurpose,
                japanese_level: editLevel,
            });
            isEditing = false;
        } catch (e) {
            editError = e.message || "Gagal memperbarui profil.";
        } finally {
            editLoading = false;
        }
    }
</script>

<div
    class="h-full overflow-y-auto custom-scroll glass-panel rounded-[2.5rem] relative transition-all duration-500"
>
    <!-- Ambient Background Glows -->
    <div
        class="absolute top-0 right-0 w-96 h-96 bg-indigo-300/20 rounded-full blur-[100px] pointer-events-none"
    ></div>
    <div
        class="absolute bottom-0 left-0 w-[450px] h-[450px] bg-fuchsia-200/10 rounded-full blur-[120px] pointer-events-none"
    ></div>

    <div class="p-6 md:p-8 relative z-10">
        <!-- ── Theme Toggle Switcher ── -->
        <div
            class="flex items-center justify-between p-4 glass-card mb-6 transition-all duration-300"
            class:border-indigo-400={$themeStore === "dark"}
            class:border-slate-200={$themeStore === "light"}
        >
            <div class="flex flex-col">
                <span
                    class="text-xs font-black uppercase tracking-wider transition-colors duration-300"
                    class:text-white={$themeStore === "dark"}
                    class:text-slate-800={$themeStore === "light"}
                >
                    Mode Tampilan
                </span>
                <span
                    class="text-[10px] transition-colors duration-300"
                    class:text-slate-400={$themeStore === "dark"}
                    class:text-slate-500={$themeStore === "light"}
                >
                    {$themeStore === "light"
                        ? "Tema Terang Aktif"
                        : "Aktifkan tema terang"}
                </span>
            </div>

            <button
                on:click={toggleTheme}
                class="relative w-16 h-8 rounded-full p-1 flex items-center transition-all duration-300 focus:outline-none cursor-pointer"
                class:bg-slate-950={$themeStore === "dark"}
                class:bg-indigo-100={$themeStore === "light"}
                class:border-white={$themeStore === "dark"}
                class:border-indigo-200={$themeStore === "light"}
                style="border-width: 1px;"
                aria-label="Toggle Theme"
            >
                <div
                    class="w-6 h-6 rounded-full bg-gradient-to-br from-indigo-500 to-fuchsia-500 shadow-md flex items-center justify-center text-xs transition-transform duration-300 ease-out transform"
                    class:translate-x-8={$themeStore === "light"}
                >
                    {$themeStore === "light" ? "☀️" : "🌙"}
                </div>
            </button>
        </div>

        <!-- ═══════════════════════════════════════════════
             PLAYER CARD
        ═══════════════════════════════════════════════ -->
        <div
            class="relative rounded-[2rem] p-[1.5px] mb-8 overflow-hidden group shadow-xl"
            style="background: linear-gradient(135deg, rgba(99,102,241,0.4), rgba(217,70,239,0.3), rgba(99,102,241,0.1));"
        >
            <div
                class="backdrop-blur-2xl rounded-[1.9rem] p-6 flex flex-col sm:flex-row items-center sm:items-start gap-6 relative transition-all duration-300 {$themeStore === 'light' ? 'bg-white/90 border border-indigo-100 shadow-xl' : 'bg-slate-800/80'}"
            >
                <!-- Hover shimmer -->
                <div
                    class="absolute inset-0 bg-gradient-to-br from-white/5 to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-700 rounded-[1.9rem]"
                ></div>

                <!-- ── Avatar ── -->
                <div class="relative shrink-0">
                    <div
                        class="w-20 h-20 md:w-24 md:h-24 bg-gradient-to-br from-indigo-400 to-fuchsia-500 rounded-2xl rotate-3 flex items-center justify-center shadow-xl transition-transform group-hover:rotate-6 duration-500 border border-white/30"
                    >
                        <span
                            class="text-3xl md:text-4xl font-black text-white -rotate-3 select-none drop-shadow"
                        >
                            {avatarChar}
                        </span>
                    </div>
                    <!-- Level Badge -->
                    <div
                        class="absolute -bottom-3 -right-3 bg-white text-indigo-700 font-black px-2.5 py-1 rounded-xl text-xs shadow-lg border border-indigo-100 z-10"
                    >
                        Lv.{$profile.level}
                    </div>
                </div>

                <!-- ── Info ── -->
                <div class="flex-grow w-full min-w-0">
                    <div
                        class="flex flex-col sm:flex-row justify-between items-center sm:items-start gap-3"
                    >
                        <div class="text-center sm:text-left">
                            <h2
                                class="text-xl md:text-2xl font-black tracking-tight capitalize leading-none truncate max-w-[180px] {$themeStore === 'light' ? 'text-slate-900' : 'text-white'}"
                            >
                                {username}
                            </h2>
                            <!-- Rank Badge -->
                            <div
                                class="inline-flex items-center gap-1.5 mt-2 px-3 py-1 rounded-xl {$themeStore === 'light' ? 'bg-indigo-50 border border-indigo-200' : 'bg-indigo-900/50 border border-indigo-400/30'}"
                            >
                                <span class="text-sm font-black {$themeStore === 'light' ? 'text-indigo-900' : 'text-white'}"
                                    >{currentRank.kanji}</span
                                >
                                <span
                                    class="text-[10px] font-black uppercase tracking-widest {currentRank.color}"
                                >
                                    {currentRank.label}
                                </span>
                                {#if nextRank}
                                    <span class="text-[9px] text-slate-400"
                                        >→ {nextRank.label}</span
                                    >
                                {:else}
                                    <span class="text-[9px] text-fuchsia-400"
                                        >★ MAX</span
                                    >
                                {/if}
                            </div>
                        </div>

                        <!-- Right: Streak + Logout -->
                        <div
                            class="flex flex-row sm:flex-col items-center sm:items-end gap-3"
                        >
                            {#if $profile.role === "admin"}
                                <a
                                    href="/admin"
                                    class="text-[10px] uppercase font-black tracking-wider text-white bg-indigo-600 hover:bg-indigo-500 border border-indigo-500 px-3 py-1.5 rounded-lg transition-all shadow-md text-center no-underline"
                                >
                                    Admin Panel
                                </a>
                            {/if}
                            <button
                                on:click={handleLogout}
                                class="text-[10px] uppercase font-bold px-3 py-1.5 rounded-lg transition-all backdrop-blur-sm cursor-pointer {$themeStore === 'light' ? 'bg-slate-100 text-slate-700 hover:text-rose-600 border border-slate-300' : 'text-slate-400 hover:text-rose-500 bg-white/40 border border-white/60'}"
                            >
                                Keluar
                            </button>
                            <div
                                class="flex flex-col items-center sm:items-end"
                            >
                                <div
                                    class="text-[9px] font-black uppercase tracking-widest mb-0.5 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-400'}"
                                >
                                    Streak
                                </div>
                                <div
                                    class="text-lg font-black text-orange-500 leading-none"
                                >
                                    🔥 {streakDays}
                                    {streakDays === 1 ? "Day" : "Days"}
                                </div>
                            </div>
                        </div>
                    </div>

                    <!-- XP Bar -->
                    <div class="mt-5">
                        <div
                            class="flex justify-between text-[10px] font-black mb-1.5 tracking-widest uppercase {$themeStore === 'light' ? 'text-slate-600' : 'text-slate-200'}"
                        >
                            <span
                                >Total XP: <span class={$themeStore === 'light' ? 'text-indigo-600 font-bold' : 'text-indigo-300'}
                                    >{$profile.xp}</span
                                ></span
                            >
                            <span class={$themeStore === 'light' ? 'text-slate-600' : 'text-slate-300'}
                                >{progressXp} / {xpNeeded} XP level ini</span
                            >
                            <span
                                >Level berikutnya: <span class={$themeStore === 'light' ? 'text-indigo-600 font-bold' : 'text-indigo-300'}
                                    >{xpForNextLevel} XP</span
                                ></span
                            >
                        </div>
                        <div
                            class="w-full rounded-full h-3.5 p-[2px] border shadow-inner {$themeStore === 'light' ? 'bg-slate-200/80 border-slate-300' : 'bg-slate-200/60 border-white/50'}"
                        >
                            <div
                                class="bg-gradient-to-r from-indigo-500 via-purple-500 to-fuchsia-400 h-full rounded-full relative overflow-hidden"
                                style="width: {$progressPercent}%"
                            >
                                <div
                                    class="absolute inset-0 bg-white/25 animate-shimmer"
                                ></div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <!-- ═══════════════════════════════════════════════
             MAIN CONTENT GRID
        ═══════════════════════════════════════════════ -->
        <div class="grid grid-cols-12 gap-6 md:gap-8">
            <!-- ── LEFT: Stats ── -->
            <div class="col-span-12 lg:col-span-7 space-y-6">
                <!-- Section Header -->
                <!-- Section Header -->
                <h3
                    class="flex items-center gap-3 text-xs font-black uppercase tracking-[0.25em] {$themeStore === 'light' ? 'text-indigo-900 font-black' : 'text-slate-300'}"
                >
                    <span class="w-1.5 h-5 bg-indigo-400 rounded-full"></span>
                    Statistik Pembelajaran
                </h3>

                <!-- Stat Cards (3 kolom) -->
                <div class="grid grid-cols-3 gap-3 md:gap-4">
                    <!-- Kanji -->
                    <div
                        class="glass-card p-4 md:p-5 group relative overflow-hidden cursor-default"
                    >
                        <div
                            class="absolute -right-2 -top-2 text-5xl md:text-6xl opacity-[0.04] group-hover:opacity-[0.09] transition-opacity duration-500 font-serif select-none"
                        >
                            漢字
                        </div>
                        <p
                            class="text-[9px] md:text-[10px] font-black uppercase tracking-widest mb-2 md:mb-3 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                        >
                            Kanji
                        </p>
                        <div class="flex items-baseline gap-1">
                            <span
                                class="text-2xl md:text-3xl font-black leading-none tabular-nums {$themeStore === 'light' ? 'text-slate-900' : 'text-white'}"
                                >{$profile.stats.kanji_mastered}</span
                            >
                            <span class="text-xs font-bold {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                                >/{$profile.stats.kanji_total}</span
                            >
                        </div>
                        <div
                            class="text-[10px] font-bold text-emerald-500 mb-2"
                        >
                            {kanjiPct}%
                        </div>
                        <div
                            class="w-full rounded-full h-1.5 overflow-hidden {$themeStore === 'light' ? 'bg-slate-200' : 'bg-slate-700'}"
                        >
                            <div
                                class="bg-gradient-to-r from-emerald-400 to-teal-400 h-full rounded-full transition-all duration-1000 shadow-[0_0_8px_rgba(52,211,153,0.4)]"
                                style="width: {kanjiPct}%"
                            ></div>
                        </div>
                    </div>

                    <!-- Vocab -->
                    <div
                        class="glass-card p-4 md:p-5 group relative overflow-hidden cursor-default"
                    >
                        <div
                            class="absolute -right-2 -top-2 text-5xl md:text-6xl opacity-[0.04] group-hover:opacity-[0.09] transition-opacity duration-500 font-serif select-none"
                        >
                            語彙
                        </div>
                        <p
                            class="text-[9px] md:text-[10px] font-black uppercase tracking-widest mb-2 md:mb-3 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                        >
                            Kosakata
                        </p>
                        <div class="flex items-baseline gap-1">
                            <span
                                class="text-2xl md:text-3xl font-black leading-none tabular-nums {$themeStore === 'light' ? 'text-slate-900' : 'text-white'}"
                                >{$profile.stats.vocab_learned}</span
                            >
                            <span class="text-xs font-bold {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                                >/{$profile.stats.vocab_total}</span
                            >
                        </div>
                        <div class="text-[10px] font-bold text-blue-400 mb-2">
                            {vocabPct}%
                        </div>
                        <div
                            class="w-full rounded-full h-1.5 overflow-hidden {$themeStore === 'light' ? 'bg-slate-200' : 'bg-slate-700'}"
                        >
                            <div
                                class="bg-gradient-to-r from-blue-400 to-cyan-400 h-full rounded-full transition-all duration-1000 shadow-[0_0_8px_rgba(96,165,250,0.4)]"
                                style="width: {vocabPct}%"
                            ></div>
                        </div>
                    </div>

                    <!-- Grammar -->
                    <div
                        class="glass-card p-4 md:p-5 group relative overflow-hidden cursor-default"
                    >
                        <div
                            class="absolute -right-2 -top-2 text-5xl md:text-6xl opacity-[0.04] group-hover:opacity-[0.09] transition-opacity duration-500 font-serif select-none"
                        >
                            文法
                        </div>
                        <p
                            class="text-[9px] md:text-[10px] font-black uppercase tracking-widest mb-2 md:mb-3 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                        >
                            Grammar
                        </p>
                        <div class="flex items-baseline gap-1">
                            <span
                                class="text-2xl md:text-3xl font-black leading-none tabular-nums {$themeStore === 'light' ? 'text-slate-900' : 'text-white'}"
                                >{$profile.stats.grammar_learned}</span
                            >
                            <span class="text-xs font-bold {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                                >/{$profile.stats.grammar_total}</span
                            >
                        </div>
                        <div class="text-[10px] font-bold text-rose-400 mb-2">
                            {grammarPct}%
                        </div>
                        <div
                            class="w-full rounded-full h-1.5 overflow-hidden {$themeStore === 'light' ? 'bg-slate-200' : 'bg-slate-700'}"
                        >
                            <div
                                class="bg-gradient-to-r from-rose-400 to-pink-400 h-full rounded-full transition-all duration-1000 shadow-[0_0_8px_rgba(251,113,133,0.4)]"
                                style="width: {grammarPct}%"
                            ></div>
                        </div>
                    </div>
                </div>

                <!-- Assimilation Rate (full width) -->
                <div class="glass-card p-5 md:p-6">
                    <div class="flex justify-between items-center mb-3">
                        <div>
                            <p
                                class="text-[10px] font-black uppercase tracking-widest mb-1 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                            >
                                Tingkat Asimilasi
                            </p>
                            <p
                                class="text-2xl font-black tabular-nums {$themeStore === 'light' ? 'text-slate-900' : 'text-white'}"
                            >
                                {$profile.stats.assimilation_rate}<span
                                    class="text-base {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                                    >%</span
                                >
                            </p>
                        </div>
                        <div class="text-right">
                            <div
                                class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl {$themeStore === 'light' ? 'bg-emerald-50 border border-emerald-200' : 'bg-emerald-900/40 border border-emerald-400/30'}"
                            >
                                <span
                                    class="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"
                                ></span>
                                <span
                                    class="text-[10px] font-black uppercase tracking-wide {$themeStore === 'light' ? 'text-emerald-700' : 'text-emerald-300'}"
                                    >Aktif Belajar</span
                                >
                            </div>
                        </div>
                    </div>
                    <div
                        class="relative h-4 w-full rounded-full border overflow-hidden shadow-inner {$themeStore === 'light' ? 'bg-slate-200 border-slate-300' : 'bg-slate-700 border-white/20'}"
                    >
                        <div
                            class="h-full bg-gradient-to-r from-emerald-400 to-teal-400 rounded-full transition-all duration-1000 relative"
                            style="width: {$profile.stats.assimilation_rate}%"
                        >
                            <!-- Stripe animation -->
                            <div class="absolute inset-0 overflow-hidden">
                                <div
                                    class="absolute inset-0 bg-[linear-gradient(45deg,rgba(255,255,255,0.25)_25%,transparent_25%,transparent_50%,rgba(255,255,255,0.25)_50%,rgba(255,255,255,0.25)_75%,transparent_75%,transparent)] bg-[length:18px_18px] animate-stripe"
                                ></div>
                            </div>
                        </div>
                    </div>
                    <p class="text-[10px] mt-2 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}">
                        Kombinasi dari progres kanji, vocab, dan grammar yang
                        dikuasai.
                    </p>
                </div>

                <!-- Target Belajar Harian (Daily Goals) -->
                <h3
                    class="flex items-center justify-between text-xs font-black uppercase tracking-[0.25em] {$themeStore === 'light' ? 'text-indigo-900 font-black' : 'text-slate-300'}"
                >
                    <span class="flex items-center gap-3">
                        <span
                            class="w-1.5 h-5 bg-gradient-to-b from-indigo-400 to-fuchsia-400 rounded-full"
                        ></span>
                        Target Belajar Harian
                    </span>
                    <button
                        on:click={startEditGoals}
                        class="text-[9px] font-black uppercase tracking-wider px-2.5 py-1 rounded-xl transition-all shadow-sm cursor-pointer {$themeStore === 'light' ? 'bg-indigo-50 border border-indigo-200 text-indigo-700 hover:bg-indigo-600 hover:text-white' : 'text-indigo-300 hover:text-white hover:bg-indigo-600 bg-indigo-900/40 border border-indigo-400/30'}"
                    >
                        ⚙️ Target
                    </button>
                </h3>
                <div class="glass-card p-5 space-y-4">
                    {#if loadingGoals}
                        <div class="flex items-center justify-center py-6">
                            <span class="text-xs animate-pulse {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-400'}"
                                >Memuat target harian...</span
                            >
                        </div>
                    {:else}
                        <!-- Waktu Belajar (Study Time) -->
                        <div class="space-y-1.5">
                            <div
                                class="flex justify-between items-baseline text-xs"
                            >
                                <span class="font-bold {$themeStore === 'light' ? 'text-slate-700' : 'text-slate-200'}"
                                    >⏱️ Waktu Belajar</span
                                >
                                <span class="font-medium {$themeStore === 'light' ? 'text-slate-600' : 'text-slate-300'}"
                                    >{dailyProgress.activity.study_minutes} / {dailyProgress
                                        .goals.study_minutes_target} menit</span
                                >
                            </div>
                            <div
                                class="relative w-full h-3 rounded-full overflow-hidden border {$themeStore === 'light' ? 'bg-slate-200 border-slate-300' : 'bg-slate-700/60 border-white/10'}"
                            >
                                <div
                                    class="h-full bg-gradient-to-r from-blue-400 to-cyan-400 rounded-full transition-all duration-700 relative"
                                    style="width: {dailyProgress.completion
                                        .minutes_pct}%"
                                >
                                    {#if dailyProgress.completion.minutes_pct >= 100}
                                        <div
                                            class="absolute inset-0 bg-white/20 animate-pulse"
                                        ></div>
                                    {/if}
                                </div>
                            </div>
                        </div>

                        <!-- Ulasan Kartu (Review Target) -->
                        <div class="space-y-1.5">
                            <div
                                class="flex justify-between items-baseline text-xs"
                            >
                                <span class="font-bold {$themeStore === 'light' ? 'text-slate-700' : 'text-slate-200'}"
                                    >🗂️ Ulasan Kartu (SRS)</span
                                >
                                <span class="font-medium {$themeStore === 'light' ? 'text-slate-600' : 'text-slate-300'}"
                                    >{dailyProgress.activity.items_reviewed} / {dailyProgress
                                        .goals.review_target} kartu</span
                                >
                            </div>
                            <div
                                class="relative w-full h-3 rounded-full overflow-hidden border {$themeStore === 'light' ? 'bg-slate-200 border-slate-300' : 'bg-slate-700/60 border-white/10'}"
                            >
                                <div
                                    class="h-full bg-gradient-to-r from-indigo-400 to-purple-400 rounded-full transition-all duration-700 relative"
                                    style="width: {dailyProgress.completion
                                        .review_pct}%"
                                >
                                    {#if dailyProgress.completion.review_pct >= 100}
                                        <div
                                            class="absolute inset-0 bg-white/20 animate-pulse"
                                        ></div>
                                    {/if}
                                </div>
                            </div>
                        </div>

                        <!-- Kosakata Baru (Vocab Target) -->
                        <div class="space-y-1.5">
                            <div
                                class="flex justify-between items-baseline text-xs"
                            >
                                <span class="font-bold {$themeStore === 'light' ? 'text-slate-700' : 'text-slate-200'}"
                                    >語彙 Kosakata Baru</span
                                >
                                <span class="font-medium {$themeStore === 'light' ? 'text-slate-600' : 'text-slate-300'}"
                                    >{dailyProgress.completion.vocab_progress} /
                                    {dailyProgress.goals.vocab_target} kata</span
                                >
                            </div>
                            <div
                                class="relative w-full h-3 rounded-full overflow-hidden border {$themeStore === 'light' ? 'bg-slate-200 border-slate-300' : 'bg-slate-700/60 border-white/10'}"
                            >
                                <div
                                    class="h-full bg-gradient-to-r from-emerald-400 to-teal-400 rounded-full transition-all duration-700 relative"
                                    style="width: {dailyProgress.completion
                                        .vocab_pct}%"
                                >
                                    {#if dailyProgress.completion.vocab_pct >= 100}
                                        <div
                                            class="absolute inset-0 bg-white/20 animate-pulse"
                                        ></div>
                                    {/if}
                                </div>
                            </div>
                        </div>

                        <!-- Grammar (Grammar Target) -->
                        <div class="space-y-1.5">
                            <div
                                class="flex justify-between items-baseline text-xs"
                            >
                                <span class="font-bold {$themeStore === 'light' ? 'text-slate-700' : 'text-slate-200'}"
                                    >文法 Tata Bahasa</span
                                >
                                <span class="font-medium {$themeStore === 'light' ? 'text-slate-600' : 'text-slate-300'}"
                                    >{dailyProgress.completion.grammar_progress}
                                    / {dailyProgress.goals.grammar_target} node</span
                                >
                            </div>
                            <div
                                class="relative w-full h-3 rounded-full overflow-hidden border {$themeStore === 'light' ? 'bg-slate-200 border-slate-300' : 'bg-slate-700/60 border-white/10'}"
                            >
                                <div
                                    class="h-full bg-gradient-to-r from-rose-400 to-pink-400 rounded-full transition-all duration-700 relative"
                                    style="width: {dailyProgress.completion
                                        .grammar_pct}%"
                                >
                                    {#if dailyProgress.completion.grammar_pct >= 100}
                                        <div
                                            class="absolute inset-0 bg-white/20 animate-pulse"
                                        ></div>
                                    {/if}
                                </div>
                            </div>
                        </div>

                        <!-- XP Harian (50 XP Target) -->
                        <div class="space-y-1.5">
                            <div
                                class="flex justify-between items-baseline text-xs"
                            >
                                <span class="font-bold {$themeStore === 'light' ? 'text-slate-700' : 'text-slate-200'}"
                                    >🔥 XP Hari Ini</span
                                >
                                <span class="font-medium {$themeStore === 'light' ? 'text-slate-600' : 'text-slate-300'}"
                                    >{dailyProgress.activity.xp_earned} / 50 XP</span
                                >
                            </div>
                            <div
                                class="relative w-full h-3 rounded-full overflow-hidden border {$themeStore === 'light' ? 'bg-slate-200 border-slate-300' : 'bg-slate-700/60 border-white/10'}"
                            >
                                <div
                                    class="h-full bg-gradient-to-r from-amber-400 to-orange-400 rounded-full transition-all duration-700 relative"
                                    style="width: {Math.min(
                                        100,
                                        Math.round(
                                            (dailyProgress.activity.xp_earned /
                                                50) *
                                                100,
                                        ),
                                    )}%"
                                >
                                    {#if dailyProgress.activity.xp_earned >= 50}
                                        <div
                                            class="absolute inset-0 bg-white/20 animate-pulse"
                                        ></div>
                                    {/if}
                                </div>
                            </div>
                        </div>
                    {/if}
                </div>
                                               <!-- Radar Penguasaan -->
                <h3
                    class="flex items-center gap-3 text-xs font-black uppercase tracking-[0.25em] {$themeStore === 'light' ? 'text-indigo-900 font-black' : 'text-slate-300'}"
                >
                    <span class="w-1.5 h-5 bg-fuchsia-400 rounded-full"></span>
                    Radar Penguasaan
                </h3>
                <div class="glass-card p-6 flex justify-center">
                    <RadarChart profile={$profile} />
                </div>

                <!-- Kalender Aktivitas Belajar (Heatmap) -->
                <h3
                    class="flex items-center gap-3 text-xs font-black uppercase tracking-[0.25em] {$themeStore === 'light' ? 'text-indigo-900 font-black' : 'text-slate-300'}"
                >
                    <span class="w-1.5 h-5 bg-indigo-400 rounded-full"></span>
                    Kalender Aktivitas Belajar
                </h3>
                <div class="glass-card p-5 overflow-hidden">
                    {#if loadingCalendar}
                        <div class="flex items-center justify-center py-6">
                            <span class="text-xs animate-pulse {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-400'}"
                                >Memuat kalender aktivitas...</span
                            >
                        </div>
                    {:else}
                        <div
                            class="flex gap-1.5 overflow-x-auto py-2 pr-1 custom-scroll max-w-full"
                        >
                            <!-- Day names column -->
                            <div
                                class="flex flex-col justify-between text-[8px] font-bold pr-1 select-none pt-2 pb-2 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-400'}"
                            >
                                <span>Min</span>
                                <span>Sel</span>
                                <span>Kam</span>
                                <span>Sab</span>
                            </div>

                            {#each getCalendarGrid() as week}
                                <div class="flex flex-col gap-1 shrink-0">
                                    {#each week as dateStr}
                                        {#if dateStr === null}
                                            <div
                                                class="w-3 h-3 rounded-sm bg-transparent"
                                            ></div>
                                        {:else}
                                            {@const activity =
                                                calendarMap.get(dateStr)}
                                            {@const xp =
                                                activity?.xp_earned ?? 0}
                                            {@const minutes =
                                                activity?.study_minutes ?? 0}
                                            {@const reviews =
                                                activity?.items_reviewed ?? 0}
                                            {@const bgClass =
                                                xp === 0
                                                    ? ($themeStore === 'light' ? 'bg-slate-200/80' : 'bg-slate-700/30')
                                                    : xp <= 15
                                                      ? "bg-indigo-900/40 border border-indigo-500/20"
                                                      : xp <= 35
                                                        ? "bg-indigo-700/60 border border-indigo-400/30"
                                                        : xp <= 70
                                                          ? "bg-indigo-500 shadow-[0_0_6px_rgba(99,102,241,0.3)]"
                                                          : "bg-fuchsia-500 shadow-[0_0_8px_rgba(217,70,239,0.5)] border border-fuchsia-300/30"}

                                            <div
                                                class="w-3 h-3 rounded-sm {bgClass} transition-all duration-300 hover:scale-125 relative group cursor-pointer"
                                            >
                                                <!-- Premium Tooltip on hover -->
                                                <div
                                                    class="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 w-48 hidden group-hover:block z-[100] bg-slate-900/95 border border-slate-700 rounded-xl p-3 shadow-xl backdrop-blur-md text-[10px] text-slate-200 font-semibold pointer-events-none select-none"
                                                >
                                                    <p
                                                        class="font-black text-indigo-400 text-[11px] mb-1"
                                                    >
                                                        {formatIndoDate(
                                                            dateStr,
                                                        )}
                                                    </p>
                                                    {#if xp > 0}
                                                        <div
                                                            class="space-y-0.5"
                                                        >
                                                            <p
                                                                class="text-white"
                                                            >
                                                                ✨ XP: {xp} XP
                                                            </p>
                                                            <p>
                                                                ⏱️ Belajar: {minutes}
                                                                menit
                                                            </p>
                                                            <p>
                                                                🗂️ Review: {reviews}
                                                                kartu
                                                            </p>
                                                        </div>
                                                    {:else}
                                                        <p
                                                            class="text-slate-400 italic"
                                                        >
                                                            Tidak ada aktivitas
                                                            belajar
                                                        </p>
                                                    {/if}
                                                </div>
                                            </div>
                                        {/if}
                                    {/each}
                                </div>
                            {/each}
                        </div>

                        <div
                            class="flex justify-between items-center text-[10px] mt-3 border-t pt-2 select-none {$themeStore === 'light' ? 'text-slate-500 border-slate-200' : 'text-slate-400 border-slate-700/30'}"
                        >
                            <span>90 Hari Terakhir</span>
                            <div class="flex items-center gap-1.5">
                                <span>Mulai</span>
                                <div
                                    class="w-2.5 h-2.5 rounded-sm {$themeStore === 'light' ? 'bg-slate-200' : 'bg-slate-700/30'}"
                                ></div>
                                <div
                                    class="w-2.5 h-2.5 rounded-sm bg-indigo-900/40 border border-indigo-500/20"
                                ></div>
                                <div
                                    class="w-2.5 h-2.5 rounded-sm bg-indigo-700/60 border border-indigo-400/30"
                                ></div>
                                <div
                                    class="w-2.5 h-2.5 rounded-sm bg-indigo-500"
                                ></div>
                                <div
                                    class="w-2.5 h-2.5 rounded-sm bg-fuchsia-500"
                                ></div>
                                <span>Rajin 🔥</span>
                            </div>
                        </div>
                    {/if}
                </div>
            </div>

            <!-- ── RIGHT: Biodata + Quests + Emblems + Knowledge Graph ── -->
            <div class="col-span-12 lg:col-span-5 space-y-6">
                <!-- Biodata Profil -->
                <h3
                    class="flex items-center gap-3 text-xs font-black uppercase tracking-[0.25em] {$themeStore === 'light' ? 'text-indigo-900 font-black' : 'text-slate-300'}"
                >
                    <span class="w-1.5 h-5 bg-indigo-500 rounded-full"></span>
                    Biodata Profil
                </h3>
                <div
                    class="glass-card p-5 relative overflow-hidden group border {$themeStore === 'light' ? 'border-indigo-200 bg-white/90' : 'border-indigo-400/30'}"
                >
                    <button
                        on:click={startEdit}
                        class="absolute top-4 right-4 text-[10px] uppercase font-black tracking-wider px-3 py-1.5 rounded-xl transition-all shadow-sm cursor-pointer animate-pulse-subtle {$themeStore === 'light' ? 'bg-indigo-50 border border-indigo-200 text-indigo-700 hover:bg-indigo-600 hover:text-white' : 'text-indigo-300 hover:text-white hover:bg-indigo-600 bg-indigo-900/40 border border-indigo-400/30'}"
                    >
                        ✏️ Edit
                    </button>

                    <div class="space-y-3 mt-1">
                        <div>
                            <span
                                class="text-[9px] font-black uppercase tracking-widest block mb-0.5 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                                >Nama Lengkap</span
                            >
                            <span class="text-sm font-bold {$themeStore === 'light' ? 'text-slate-900' : 'text-white'}"
                                >{$profile.full_name || "-"}</span
                            >
                        </div>
                        <div class="grid grid-cols-2 gap-4">
                            <div>
                                <span
                                    class="text-[9px] font-black uppercase tracking-widest block mb-0.5 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                                    >Umur</span
                                >
                                <span class="text-sm font-bold {$themeStore === 'light' ? 'text-slate-900' : 'text-white'}"
                                    >{$profile.age
                                        ? `${$profile.age} Tahun`
                                        : "-"}</span
                                >
                            </div>
                            <div>
                                <span
                                    class="text-[9px] font-black uppercase tracking-widest block mb-0.5 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                                    >Gender</span
                                >
                                <span class="text-sm font-bold {$themeStore === 'light' ? 'text-slate-900' : 'text-white'}"
                                    >{$profile.gender === "male"
                                        ? "Laki-laki"
                                        : $profile.gender === "female"
                                          ? "Perempuan"
                                          : $profile.gender ===
                                              "prefer_not_to_say"
                                            ? "Tidak menyebutkan"
                                            : "-"}</span
                                >
                            </div>
                        </div>
                        <div>
                            <span
                                class="text-[9px] font-black uppercase tracking-widest block mb-0.5 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                                >Asal Negara</span
                            >
                            <span class="text-sm font-bold {$themeStore === 'light' ? 'text-slate-900' : 'text-white'}"
                                >{$profile.country || "-"}</span
                            >
                        </div>
                        <div>
                            <span
                                class="text-[9px] font-black uppercase tracking-widest block mb-0.5 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                                >Tujuan Belajar</span
                            >
                            <span class="text-sm font-bold {$themeStore === 'light' ? 'text-slate-900' : 'text-white'}"
                                >{$profile.study_purpose === "akademik"
                                    ? "Akademik / Sekolah"
                                    : $profile.study_purpose === "kerja"
                                      ? "Bekerja di Jepang"
                                      : $profile.study_purpose === "hobi"
                                        ? "Hobi / Anime / Manga"
                                        : $profile.study_purpose === "wisata"
                                          ? "Wisata ke Jepang"
                                          : "-"}</span
                            >
                        </div>
                        <div>
                            <span
                                class="text-[9px] font-black uppercase tracking-widest block mb-0.5 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                                >Level Bahasa Jepang</span
                            >
                            <span class="text-sm font-bold {$themeStore === 'light' ? 'text-slate-900' : 'text-white'}"
                                >{$profile.japanese_level === "beginner"
                                    ? "Pemula (belum bisa)"
                                    : $profile.japanese_level === "basic"
                                      ? "Dasar (tahu sedikit)"
                                      : $profile.japanese_level ===
                                          "intermediate"
                                        ? "Menengah (bisa percakapan dasar)"
                                        : "-"}</span
                            >
                        </div>
                    </div>
                </div>

                <!-- Misi & Quest N5 -->
                <h3
                    class="flex items-center gap-3 text-xs font-black uppercase tracking-[0.25em] {$themeStore === 'light' ? 'text-indigo-900 font-black' : 'text-slate-300'}"
                >
                    <span class="w-1.5 h-5 bg-amber-500 rounded-full"></span>
                    Misi & Quest N5
                </h3>
                <div class="glass-card p-5">
                    <div class="flex items-center justify-between mb-4">
                        <div>
                            <p
                                class="text-[10px] font-black uppercase tracking-widest mb-1 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}"
                            >
                                Quest N5
                            </p>
                            <p class="text-xl font-black {$themeStore === 'light' ? 'text-slate-900' : 'text-white'}">
                                {completedQuestCount}
                                <span class="font-bold text-base {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-400'}"
                                    >/ {totalQuestCount} Level</span
                                >
                            </p>
                        </div>
                        <div
                            class="w-14 h-14 rounded-2xl bg-gradient-to-br from-amber-400 to-orange-500 flex items-center justify-center text-2xl shadow-lg shadow-amber-500/30"
                        >
                            ⚔️
                        </div>
                    </div>
                    <div class="flex gap-1.5">
                        {#each Array(totalQuestCount) as _, i}
                            <div
                                class="flex-1 h-2 rounded-full transition-all duration-700
                                {i < completedQuestCount
                                    ? 'bg-gradient-to-r from-amber-400 to-orange-400'
                                    : ($themeStore === 'light' ? 'bg-slate-200' : 'bg-slate-600/70')}"
                            ></div>
                        {/each}
                    </div>
                    <p class="text-[10px] mt-2 {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}">
                        {completedQuestCount === 0
                            ? "Mulai Quest untuk mengumpulkan XP!"
                            : `${totalQuestCount - completedQuestCount} level lagi untuk jadi N5 Sage! 🌿`}
                    </p>
                </div>

                <!-- Emblem Aktif -->
                <h3
                    class="flex items-center gap-3 text-xs font-black uppercase tracking-[0.25em] {$themeStore === 'light' ? 'text-indigo-900 font-black' : 'text-slate-300'}"
                >
                    <span class="w-1.5 h-5 bg-orange-400 rounded-full"></span>
                    Emblem Aktif
                </h3>
                <div class="glass-card p-2">
                    <EquippedEmblems profile={$profile} />
                </div>

                <!-- Status Knowledge Graph -->
                <h3
                    class="flex items-center gap-3 text-xs font-black uppercase tracking-[0.25em] {$themeStore === 'light' ? 'text-indigo-900 font-black' : 'text-slate-300'}"
                >
                    <span class="w-1.5 h-5 bg-teal-400 rounded-full"></span>
                    Status Knowledge Graph
                </h3>
                <div
                    class="glass-card p-5 border {$themeStore === 'light' ? 'border-indigo-200 bg-indigo-50/50' : 'border-indigo-400/30 bg-indigo-900/30'}"
                >
                    <div class="space-y-2.5">
                        <div class="flex justify-between items-center">
                            <span class="text-xs font-medium {$themeStore === 'light' ? 'text-slate-700' : 'text-slate-300'}"
                                >Node Grammar Dikuasai</span
                            >
                            <span class="text-xs font-black text-indigo-500"
                                >{$profile.stats.grammar_learned} node</span
                            >
                        </div>
                        <div class="flex justify-between items-center">
                            <span class="text-xs font-medium {$themeStore === 'light' ? 'text-slate-700' : 'text-slate-300'}"
                                >Node Dipelajari</span
                            >
                            <span class="text-xs font-black text-blue-500"
                                >{$profile.mastery_path?.filter(
                                    (n) => n.status !== "LOCKED",
                                ).length ?? 0} node</span
                            >
                        </div>
                        <div class="flex justify-between items-center">
                            <span class="text-xs font-medium {$themeStore === 'light' ? 'text-slate-700' : 'text-slate-300'}"
                                >Peta Materi</span
                            >
                            <span class="text-xs font-black text-emerald-500"
                                >{$profile.mastery_path?.length ?? 0} total node</span
                            >
                        </div>
                    </div>
                    <p class="text-[10px] mt-3 leading-relaxed {$themeStore === 'light' ? 'text-slate-500' : 'text-slate-300'}">
                        Data diambil dari Knowledge Graph N5. Node yang MASTERED
                        digunakan untuk membuka level Quest berikutnya.
                    </p>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- Edit Profile Modal -->
{#if isEditing}
    <div
        class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-md"
        transition:fade={{ duration: 200 }}
    >
        <!-- Modal Backdrop click to close -->
        <button
            type="button"
            class="absolute inset-0 w-full h-full cursor-default bg-transparent border-none"
            on:click={() => (isEditing = false)}
            aria-label="Tutup modal"
        ></button>

        <div
            class="bg-white/95 backdrop-blur-2xl border border-white/50 rounded-[2.5rem] w-full max-w-lg p-6 md:p-8 shadow-2xl relative z-10 flex flex-col max-h-[90vh] overflow-hidden"
            transition:fly={{ y: 20, duration: 300 }}
        >
            <!-- Modal Header -->
            <div class="flex justify-between items-center mb-6">
                <h3
                    class="text-xl font-black text-slate-900 tracking-tight flex items-center gap-2"
                >
                    👤 Edit Biodata Profil
                </h3>
                <button
                    type="button"
                    on:click={() => (isEditing = false)}
                    class="w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-500 hover:text-slate-700 flex items-center justify-center transition-all border-none font-bold cursor-pointer"
                    aria-label="Tutup"
                >
                    ✕
                </button>
            </div>

            <!-- Modal Content - Scrollable -->
            <div class="flex-1 overflow-y-auto pr-2 custom-scroll space-y-4">
                {#if editError}
                    <div
                        class="p-3.5 bg-rose-50 border border-rose-100 rounded-2xl text-xs font-bold text-rose-600 flex items-center gap-2"
                    >
                        ⚠️ {editError}
                    </div>
                {/if}

                <!-- Nama Lengkap -->
                <div class="flex flex-col gap-1.5">
                    <label
                        for="edit-fullname"
                        class="text-xs font-black text-slate-400 uppercase tracking-wider"
                        >Nama Lengkap</label
                    >
                    <input
                        id="edit-fullname"
                        type="text"
                        bind:value={editFullName}
                        class="w-full px-4 py-3 bg-slate-100/80 border border-slate-200 rounded-2xl text-sm font-medium text-slate-800 focus:outline-none focus:border-indigo-500 focus:bg-white transition-all shadow-inner"
                        placeholder="Nama lengkap"
                    />
                </div>

                <div class="grid grid-cols-2 gap-4">
                    <!-- Umur -->
                    <div class="flex flex-col gap-1.5">
                        <label
                            for="edit-age"
                            class="text-xs font-black text-slate-400 uppercase tracking-wider"
                            >Umur</label
                        >
                        <input
                            id="edit-age"
                            type="number"
                            bind:value={editAge}
                            class="w-full px-4 py-3 bg-slate-100/80 border border-slate-200 rounded-2xl text-sm font-medium text-slate-800 focus:outline-none focus:border-indigo-500 focus:bg-white transition-all shadow-inner"
                            placeholder="22"
                            min="10"
                            max="99"
                        />
                    </div>

                    <!-- Gender -->
                    <div class="flex flex-col gap-1.5">
                        <label
                            for="edit-gender"
                            class="text-xs font-black text-slate-400 uppercase tracking-wider"
                            >Gender</label
                        >
                        <select
                            id="edit-gender"
                            bind:value={editGender}
                            class="w-full px-4 py-3 bg-slate-100/80 border border-slate-200 rounded-2xl text-sm font-medium text-slate-800 focus:outline-none focus:border-indigo-500 focus:bg-white transition-all shadow-inner appearance-none cursor-pointer"
                        >
                            <option value="male">Laki-laki</option>
                            <option value="female">Perempuan</option>
                            <option value="prefer_not_to_say"
                                >Tidak menyebutkan</option
                            >
                        </select>
                    </div>
                </div>

                <!-- Asal Negara -->
                <div class="flex flex-col gap-1.5 relative">
                    <label
                        for="edit-country"
                        class="text-xs font-black text-slate-400 uppercase tracking-wider"
                        >Asal Negara</label
                    >
                    <input
                        id="edit-country"
                        type="text"
                        bind:value={countrySearchQuery}
                        on:focus={() => (showCountryDropdown = true)}
                        on:blur={() =>
                            setTimeout(
                                () => (showCountryDropdown = false),
                                250,
                            )}
                        class="w-full px-4 py-3 bg-slate-100/80 border border-slate-200 rounded-2xl text-sm font-medium text-slate-800 focus:outline-none focus:border-indigo-500 focus:bg-white transition-all shadow-inner"
                        placeholder="Cari asal negara..."
                    />

                    {#if showCountryDropdown}
                        <div
                            class="absolute z-[60] left-0 right-0 top-full mt-1 max-h-48 overflow-y-auto bg-white border border-slate-200 rounded-2xl shadow-xl custom-scroll"
                        >
                            {#each filteredCountries as c}
                                <button
                                    type="button"
                                    on:click={() => {
                                        countrySearchQuery = c;
                                        editCountry = c;
                                        showCountryDropdown = false;
                                    }}
                                    class="w-full text-left px-4 py-2.5 text-sm text-slate-700 hover:bg-indigo-600 hover:text-white transition bg-transparent border-none cursor-pointer"
                                >
                                    {c}
                                </button>
                            {/each}
                            {#if filteredCountries.length === 0}
                                <div class="px-4 py-2.5 text-sm text-slate-400">
                                    Negara tidak ditemukan
                                </div>
                            {/if}
                        </div>
                    {/if}
                </div>

                <!-- Tujuan Belajar -->
                <div class="flex flex-col gap-1.5">
                    <label
                        for="edit-purpose"
                        class="text-xs font-black text-slate-400 uppercase tracking-wider"
                        >Tujuan Belajar</label
                    >
                    <select
                        id="edit-purpose"
                        bind:value={editPurpose}
                        class="w-full px-4 py-3 bg-slate-100/80 border border-slate-200 rounded-2xl text-sm font-medium text-slate-800 focus:outline-none focus:border-indigo-500 focus:bg-white transition-all shadow-inner appearance-none cursor-pointer"
                    >
                        <option value="">-- Pilih --</option>
                        <option value="akademik">Akademik / Sekolah</option>
                        <option value="kerja">Bekerja di Jepang</option>
                        <option value="hobi">Hobi / Anime / Manga</option>
                        <option value="wisata">Wisata ke Jepang</option>
                    </select>
                </div>

                <!-- Level Bahasa Jepang -->
                <div class="flex flex-col gap-1.5">
                    <label
                        for="edit-level"
                        class="text-xs font-black text-slate-400 uppercase tracking-wider"
                        >Level Bahasa Jepang</label
                    >
                    <select
                        id="edit-level"
                        bind:value={editLevel}
                        class="w-full px-4 py-3 bg-slate-100/80 border border-slate-200 rounded-2xl text-sm font-medium text-slate-800 focus:outline-none focus:border-indigo-500 focus:bg-white transition-all shadow-inner appearance-none cursor-pointer"
                    >
                        <option value="beginner">Pemula (belum bisa)</option>
                        <option value="basic">Dasar (tahu sedikit)</option>
                        <option value="intermediate"
                            >Menengah (bisa percakapan dasar)</option
                        >
                    </select>
                </div>
            </div>

            <!-- Modal Footer -->
            <div
                class="flex justify-end gap-3 mt-6 pt-4 border-t border-slate-100"
            >
                <button
                    type="button"
                    on:click={() => (isEditing = false)}
                    class="px-5 py-2.5 bg-slate-100 hover:bg-slate-200 text-slate-600 font-bold rounded-xl transition-all border-none text-sm cursor-pointer"
                >
                    Batal
                </button>
                <button
                    type="button"
                    on:click={handleSave}
                    disabled={editLoading}
                    class="px-5 py-2.5 bg-gradient-to-r from-indigo-500 to-fuchsia-500 text-white font-bold rounded-xl shadow-lg hover:shadow-indigo-500/25 hover:scale-[1.02] active:scale-[0.98] transition-all disabled:opacity-50 border-none text-sm cursor-pointer"
                >
                    {editLoading ? "Menyimpan..." : "Simpan Perubahan"}
                </button>
            </div>
        </div>
    </div>
{/if}

<!-- Edit Daily Goals Modal -->
{#if isEditingGoals}
    <div
        class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-md"
        transition:fade={{ duration: 200 }}
    >
        <!-- Modal Backdrop click to close -->
        <button
            type="button"
            class="absolute inset-0 w-full h-full cursor-default bg-transparent border-none"
            on:click={() => (isEditingGoals = false)}
            aria-label="Tutup modal"
        ></button>

        <div
            class="bg-white/95 backdrop-blur-2xl border border-white/50 rounded-[2.5rem] w-full max-w-md p-6 md:p-8 shadow-2xl relative z-10 flex flex-col max-h-[90vh] overflow-hidden"
            transition:fly={{ y: 20, duration: 300 }}
        >
            <!-- Modal Header -->
            <div class="flex justify-between items-center mb-6">
                <h3
                    class="text-xl font-black text-slate-900 tracking-tight flex items-center gap-2"
                >
                    🎯 Sesuaikan Target Harian
                </h3>
                <button
                    type="button"
                    on:click={() => (isEditingGoals = false)}
                    class="w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-500 hover:text-slate-700 flex items-center justify-center transition-all border-none font-bold cursor-pointer"
                    aria-label="Tutup"
                >
                    ✕
                </button>
            </div>

            <!-- Modal Content - Scrollable -->
            <div class="flex-1 overflow-y-auto pr-2 custom-scroll space-y-4">
                {#if goalsError}
                    <div
                        class="p-3.5 bg-rose-50 border border-rose-100 rounded-2xl text-xs font-bold text-rose-600 flex items-center gap-2"
                    >
                        ⚠️ {goalsError}
                    </div>
                {/if}

                <!-- Waktu Belajar Target -->
                <div class="flex flex-col gap-1.5">
                    <label
                        for="edit-study-minutes-target"
                        class="text-xs font-black text-slate-400 uppercase tracking-wider"
                        >⏱️ Target Waktu Belajar (Menit)</label
                    >
                    <input
                        id="edit-study-minutes-target"
                        type="number"
                        bind:value={editStudyMinutesTarget}
                        class="w-full px-4 py-3 bg-slate-100/80 border border-slate-200 rounded-2xl text-sm font-medium text-slate-800 focus:outline-none focus:border-indigo-500 focus:bg-white transition-all shadow-inner"
                        min="1"
                        max="180"
                    />
                </div>

                <!-- Review Target -->
                <div class="flex flex-col gap-1.5">
                    <label
                        for="edit-review-target"
                        class="text-xs font-black text-slate-400 uppercase tracking-wider"
                        >🗂️ Target Review Kartu (SRS)</label
                    >
                    <input
                        id="edit-review-target"
                        type="number"
                        bind:value={editReviewTarget}
                        class="w-full px-4 py-3 bg-slate-100/80 border border-slate-200 rounded-2xl text-sm font-medium text-slate-800 focus:outline-none focus:border-indigo-500 focus:bg-white transition-all shadow-inner"
                        min="1"
                        max="100"
                    />
                </div>

                <!-- Vocab Target -->
                <div class="flex flex-col gap-1.5">
                    <label
                        for="edit-vocab-target"
                        class="text-xs font-black text-slate-400 uppercase tracking-wider"
                        >語彙 Target Kosakata Baru</label
                    >
                    <input
                        id="edit-vocab-target"
                        type="number"
                        bind:value={editVocabTarget}
                        class="w-full px-4 py-3 bg-slate-100/80 border border-slate-200 rounded-2xl text-sm font-medium text-slate-800 focus:outline-none focus:border-indigo-500 focus:bg-white transition-all shadow-inner"
                        min="1"
                        max="50"
                    />
                </div>

                <!-- Grammar Target -->
                <div class="flex flex-col gap-1.5">
                    <label
                        for="edit-grammar-target"
                        class="text-xs font-black text-slate-400 uppercase tracking-wider"
                        >文法 Target Tata Bahasa (Node)</label
                    >
                    <input
                        id="edit-grammar-target"
                        type="number"
                        bind:value={editGrammarTarget}
                        class="w-full px-4 py-3 bg-slate-100/80 border border-slate-200 rounded-2xl text-sm font-medium text-slate-800 focus:outline-none focus:border-indigo-500 focus:bg-white transition-all shadow-inner"
                        min="1"
                        max="20"
                    />
                </div>
            </div>

            <!-- Modal Footer -->
            <div
                class="flex justify-end gap-3 mt-6 pt-4 border-t border-slate-100"
            >
                <button
                    type="button"
                    on:click={() => (isEditingGoals = false)}
                    class="px-5 py-2.5 bg-slate-100 hover:bg-slate-200 text-slate-600 font-bold rounded-xl transition-all border-none text-sm cursor-pointer"
                >
                    Batal
                </button>
                <button
                    type="button"
                    on:click={handleSaveGoals}
                    disabled={goalsLoading}
                    class="px-5 py-2.5 bg-gradient-to-r from-indigo-500 to-fuchsia-500 text-white font-bold rounded-xl shadow-lg hover:shadow-indigo-500/25 hover:scale-[1.02] active:scale-[0.98] transition-all disabled:opacity-50 border-none text-sm cursor-pointer"
                >
                    {goalsLoading ? "Menyimpan..." : "Simpan Target"}
                </button>
            </div>
        </div>
    </div>
{/if}

<style>
    @keyframes shimmer {
        0% {
            transform: translateX(-100%);
        }
        100% {
            transform: translateX(200%);
        }
    }
    .animate-shimmer {
        background: linear-gradient(
            90deg,
            transparent,
            rgba(255, 255, 255, 0.4),
            transparent
        );
        animation: shimmer 2s infinite;
        position: absolute;
        inset: 0;
    }

    @keyframes stripe {
        0% {
            background-position: 0 0;
        }
        100% {
            background-position: 36px 0;
        }
    }
    .animate-stripe {
        animation: stripe 0.8s linear infinite;
    }

    @keyframes pulse-subtle {
        0%,
        100% {
            opacity: 1;
            transform: scale(1);
        }
        50% {
            opacity: 0.85;
            transform: scale(0.98);
        }
    }
    .animate-pulse-subtle {
        animation: pulse-subtle 3s ease-in-out infinite;
    }
</style>
