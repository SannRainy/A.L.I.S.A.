/**
 * Portfolio Preview Mock Data & Smart AI Tutor Simulator
 * Used by SvelteKit Serverless API (/api/v1/[...path]) on Vercel
 * when the full Python/Neo4j/Ollama backend is not running.
 */

export const PREVIEW_USER_PROFILE = {
    id: 'demo-preview-user',
    email: 'krisna.demo@alisa-tutor.jp',
    full_name: 'Krisna (Portfolio Preview)',
    xp: 1250,
    level: 5,
    streak_days: 7,
    japanese_level: 'beginner',
    study_purpose: 'JLPT N5 & Percakapan Sehari-hari',
    placement_completed: true,
    equipped_badge: 'n5_explorer',
    stats: {
        kanji_mastered: 28,
        kanji_total: 103,
        vocab_learned: 145,
        vocab_total: 800,
        grammar_learned: 18,
        grammar_total: 100,
        assimilation_rate: 76
    },
    mastery_path: [
        { id: 'v_watashi', label: '私 (watashi)', type: 'vocab', status: 'MASTERED', last_reviewed: new Date().toISOString() },
        { id: 'g_wa', label: 'は (Topik)', type: 'grammar', status: 'MASTERED', last_reviewed: new Date().toISOString() },
        { id: 'g_desu', label: 'です (Copula)', type: 'grammar', status: 'MASTERED', last_reviewed: new Date().toISOString() },
        { id: 'k_nichi', label: '日 (Matahari/Hari)', type: 'kanji', status: 'MASTERED', last_reviewed: new Date().toISOString() },
        { id: 'k_hon', label: '本 (Buku/Asal)', type: 'kanji', status: 'LEARNED', last_reviewed: new Date(Date.now() - 2 * 86400000).toISOString() },
        { id: 'v_gakusei', label: '学生 (Pelajar)', type: 'vocab', status: 'LEARNED', last_reviewed: new Date(Date.now() - 8 * 86400000).toISOString() },
        { id: 'g_wo', label: 'を (Objek)', type: 'grammar', status: 'LEARNED', last_reviewed: new Date().toISOString() },
        { id: 'g_ni', label: 'に (Waktu/Tujuan)', type: 'grammar', status: 'AVAILABLE', last_reviewed: null },
        { id: 'k_gaku', label: '学 (Belajar)', type: 'kanji', status: 'AVAILABLE', last_reviewed: null },
        { id: 'g_masu', label: '〜ます (Sopan)', type: 'grammar', status: 'AVAILABLE', last_reviewed: null },
        { id: 'g_te_form', label: '〜て形 (Bentuk-Te)', type: 'grammar', status: 'LOCKED', last_reviewed: null },
        { id: 'k_taberu', label: '食 (Makan)', type: 'kanji', status: 'LOCKED', last_reviewed: null }
    ]
};

export const PREVIEW_ACHIEVEMENTS = {
    completed_quests: ['quest_1', 'quest_2', 'quest_3'],
    badges: [
        { id: 'first_chat', name: 'Hajimemashite!', description: 'Berbicara pertama kali dengan A.L.I.S.A.', unlocked: true },
        { id: 'n5_explorer', name: 'N5 Explorer', description: 'Menyelesaikan 3 Quest dasar N5', unlocked: true },
        { id: 'streak_7', name: '7-Day Streak', description: 'Belajar 7 hari berturut-turut', unlocked: true }
    ]
};

export const PREVIEW_KG_NODES = {
    v_watashi: {
        id: 'v_watashi',
        label: '私',
        type: 'vocab',
        reading: 'わたし (watashi)',
        meaning: 'Saya / Aku (netral & sopan)',
        jlpt: 'N5',
        example_jp: '私はクリスです。',
        example_id: 'Saya adalah Chris.',
        prerequisites: []
    },
    g_wa: {
        id: 'g_wa',
        label: 'は (wa)',
        type: 'grammar',
        reading: 'wa (ditulis は)',
        meaning: 'Partikel penanda topik kalimat ("mengenai...")',
        jlpt: 'N5',
        example_jp: '日本語は面白いです。',
        example_id: 'Bahasa Jepang itu menarik.',
        prerequisites: ['v_watashi']
    },
    g_desu: {
        id: 'g_desu',
        label: 'です (desu)',
        type: 'grammar',
        reading: 'desu',
        meaning: 'Kopula sopan untuk mengakhiri kalimat kata benda/sifat',
        jlpt: 'N5',
        example_jp: '私は学生です。',
        example_id: 'Saya adalah pelajar.',
        prerequisites: ['g_wa']
    },
    k_nichi: {
        id: 'k_nichi',
        label: '日',
        type: 'kanji',
        reading: 'ニチ / ジツ / ひ / か',
        meaning: 'Hari, Matahari, Jepang',
        jlpt: 'N5',
        example_jp: '毎日日本語を勉強します。',
        example_id: 'Setiap hari belajar bahasa Jepang.',
        prerequisites: []
    },
    k_hon: {
        id: 'k_hon',
        label: '本',
        type: 'kanji',
        reading: 'ホン / もと',
        meaning: 'Buku, Asal / Pokok',
        jlpt: 'N5',
        example_jp: '日本 (Nihon) = Jepang, 本を読む = Membaca buku',
        example_id: 'Buku / Asal mula.',
        prerequisites: ['k_nichi']
    },
    g_te_form: {
        id: 'g_te_form',
        label: '〜て形',
        type: 'grammar',
        reading: 'te-kei',
        meaning: 'Bentuk sambung kata kerja (meminta tolong, sedang melakukan, urutan)',
        jlpt: 'N5',
        example_jp: 'ちょっと待ってください。',
        example_id: 'Tolong tunggu sebentar.',
        prerequisites: ['g_masu', 'g_wo']
    }
};

export const PREVIEW_READING_PASSAGES = [
    {
        id: 'read_1',
        level: 'beginner',
        title: 'じこしょうかい (Perkenalan Diri)',
        text: '私はクリスです。学生です。日本語の文化が好きです。毎日日本語を練習します。すみません、あなたも学生ですか。',
        translation: 'Saya adalah Chris. Saya pelajar. Saya suka budaya Jepang. Setiap hari melatih bahasa Jepang. Permisi, apakah Anda juga seorang pelajar?',
        vocab_annotations: [
            { word: '私', reading: 'watashi', meaning: 'saya' },
            { word: '学生', reading: 'gakusei', meaning: 'pelajar' },
            { word: '日本語', reading: 'nihongo', meaning: 'bahasa Jepang' },
            { word: '文化', reading: 'bunka', meaning: 'budaya' },
            { word: '好き', reading: 'suki', meaning: 'suka' },
            { word: '毎日', reading: 'mainichi', meaning: 'setiap hari' },
            { word: '練習', reading: 'renshuu', meaning: 'latihan / melatih' }
        ],
        questions: [
            { id: 'rq_1_1', question: 'クリスさんは何が好きですか。', question_id: 'Apa yang disukai oleh Chris?', options: ['スポーツ', '文化', '野菜', 'お酒'], correct: 1 },
            { id: 'rq_1_2', question: 'クリスさんは毎日何をしますか。', question_id: 'Apa yang dilakukan Chris setiap hari?', options: ['サッカー', '映画', '練習', '料理'], correct: 2 }
        ]
    },
    {
        id: 'read_2',
        level: 'beginner',
        title: 'お昼ご飯を食べませんか (Makan Siang Bersama)',
        text: 'A: 私と一緒に お昼ご飯を 食べませんか。\nB: いいですね。駅の 近くの レストランで 食べましょう。\nA: 私は 魚が 好きですが、肉も 好きです。\nB: じゃあ、駅で 会いましょうね。お茶か コーヒーも 飲みましょう。',
        translation: 'A: Maukah Anda makan siang bersama saya? B: Bagus ya. Mari makan di restoran dekat stasiun. A: Saya suka ikan, tapi saya juga suka daging. B: Kalau begitu, mari bertemu di stasiun ya. Mari minum teh atau kopi juga.',
        vocab_annotations: [
            { word: 'お昼ご飯', reading: 'ohiru gohan', meaning: 'makan siang' },
            { word: '一緒に', reading: 'issho ni', meaning: 'bersama-sama' },
            { word: '駅', reading: 'eki', meaning: 'stasiun' },
            { word: '近く', reading: 'chikaku', meaning: 'dekat' },
            { word: '魚', reading: 'sakana', meaning: 'ikan' },
            { word: '肉', reading: 'niku', meaning: 'daging' },
            { word: 'お茶', reading: 'ocha', meaning: 'teh' },
            { word: 'コーヒー', reading: 'koohii', meaning: 'kopi' }
        ],
        questions: [
            { id: 'rq_2_1', question: '二人はどこで会いますか。', question_id: 'Di mana mereka berdua akan bertemu?', options: ['学校', 'レストラン', '駅', '公園'], correct: 2 },
            { id: 'rq_2_2', question: '二人は何を飲みますか。', question_id: 'Apa yang akan mereka minum?', options: ['水かお酒', 'お茶かコーヒー', 'ジュース', '牛乳'], correct: 1 }
        ]
    },
    {
        id: 'read_3',
        level: 'intermediate',
        title: 'ケーキの作り方とお箸 (Cara Membuat Kue dan Sumpit)',
        text: '私は ケーキを 作るのが 好きです。あなたは ケーキの 作り方を 知っていますか。とても 簡単ですよ。\n\nでも、私は おはしの 使い方が 下手です。おはしの 使い方が 上手になりたいです。教えてください。',
        translation: 'Saya suka membuat kue. Apakah Anda tahu cara membuat kue? Sangat mudah lho. Tapi, saya payah dalam menggunakan sumpit. Saya ingin menjadi mahir dalam menggunakan sumpit. Tolong ajari saya.',
        vocab_annotations: [
            { word: '作り方', reading: 'tsukurikata', meaning: 'cara membuat' },
            { word: '知っています', reading: 'shitteimasu', meaning: 'tahu/mengetahui' },
            { word: '簡単', reading: 'kantan', meaning: 'mudah' },
            { word: 'おはし', reading: 'ohashi', meaning: 'sumpit' },
            { word: '使い方', reading: 'tsukaikata', meaning: 'cara menggunakan' },
            { word: '下手', reading: 'heta', meaning: 'payah/tidak mahir' },
            { word: '上手', reading: 'jouzu', meaning: 'mahir/pandai' }
        ],
        questions: [
            { id: 'rq_3_1', question: '私は何を作るのが好きですか。', question_id: 'Saya suka membuat apa?', options: ['おはし', '料理', 'ケーキ', 'ごはん'], correct: 2 },
            { id: 'rq_3_2', question: '私は何が下手ですか。', question_id: 'Saya payah dalam hal apa?', options: ['おはしの使い方', 'ケーキの作り方', '日本語の勉強', 'お茶を飲むこと'], correct: 0 }
        ]
    },
    {
        id: 'read_4',
        level: 'intermediate',
        title: '日曜日の予定と趣味 (Rencana Hari Minggu dan Hobi)',
        text: '日曜日は 買い物したり、映画を 見たりしました。自転車が こわれたから、新しい 自転車を 買いに 行きました。\n日本語を もっと 勉強したいですから、日本語の 本も 買いました。将来は 日本の 会社で 働きたいです。',
        translation: 'Pada hari Minggu saya pergi belanja dan menonton film. Karena sepeda saya rusak, saya pergi membeli sepeda baru. Karena saya ingin belajar bahasa Jepang lebih banyak, saya juga membeli buku bahasa Jepang. Di masa depan, saya ingin bekerja di perusahaan Jepang.',
        vocab_annotations: [
            { word: '買い物', reading: 'kaimono', meaning: 'belanja' },
            { word: '映画', reading: 'eiga', meaning: 'film' },
            { word: '自転車', reading: 'jitensha', meaning: 'sepeda' },
            { word: '新しい', reading: 'atarashii', meaning: 'baru' },
            { word: '将来', reading: 'shourai', meaning: 'masa depan' },
            { word: '会社', reading: 'kaisha', meaning: 'perusahaan' }
        ],
        questions: [
            { id: 'rq_4_1', question: '日曜日に何をしましたか。', question_id: 'Apa yang dilakukan di hari Minggu?', options: ['運動したり本を読んだりした', '買い物したり映画を見たりした', '仕事をしたり掃除をしたりした', '旅行したり歌ったりした'], correct: 1 },
            { id: 'rq_4_2', question: 'なぜ日本語の本を買いましたか。', question_id: 'Mengapa membeli buku bahasa Jepang?', options: ['日本語をもっと勉強したいから', '自転車がこわれたから', '友達にあげるから', '安かったから'], correct: 0 },
            { id: 'rq_4_3', question: '将来はどこで働きたいですか。', question_id: 'Di mana ingin bekerja di masa depan?', options: ['アメリカの会社', '日本の会社', '学校', 'デパート'], correct: 1 }
        ]
    },
    {
        id: 'read_5',
        level: 'advanced',
        title: '準備と美味しい料理 (Persiapan dan Masakan Lezat)',
        text: '今日の お昼ご飯は 食堂が とても 混んでいます。でも、私の 家には 料理が 作ってありますから、家で 食べます。\nお母さんは 「肉だけじゃなくて、野菜も 食べたほうが いいですよ」と言いました。寝る前には スマホを 見ては いけません。早く 寝たほうが いいです。',
        translation: 'Makan siang hari ini kafetaria sangat ramai. Tapi, karena masakan sudah dibuat di rumah saya, saya makan di rumah. Ibu berkata "Jangan hanya makan daging saja, lebih baik makan sayur juga". Sebelum tidur, tidak boleh melihat HP. Lebih baik tidur awal.',
        vocab_annotations: [
            { word: '食堂', reading: 'shokudou', meaning: 'kafetaria' },
            { word: '混んでいます', reading: 'kondeimasu', meaning: 'ramai/padat' },
            { word: '料理', reading: 'ryouri', meaning: 'masakan' },
            { word: '作ってあります', reading: 'tsukutte arimasu', meaning: 'sudah dibuat' },
            { word: '野菜', reading: 'yasai', meaning: 'sayuran' },
            { word: '寝る前', reading: 'neru mae', meaning: 'sebelum tidur' }
        ],
        questions: [
            { id: 'rq_5_1', question: 'なぜ今日は家でお昼ごはんを食べますか。', question_id: 'Berdasarkan teks, mengapa makan siang di rumah hari ini?', options: ['食堂が休みだから', 'お金がないから', '料理が作ってあるから', '友達が来るから'], correct: 2 },
            { id: 'rq_5_2', question: 'お母さんは何を食べたほうがいいと言いましたか。', question_id: 'Ibu menyarankan untuk makan apa?', options: ['肉だけ', '魚だけ', '野菜も', '甘いもの'], correct: 2 },
            { id: 'rq_5_3', question: '寝る前に何をしてはいけませんか。', question_id: 'Apa yang tidak boleh dilakukan sebelum tidur?', options: ['スマホを見ること', 'お茶を飲むこと', '歯を磨くこと', '本を読むこと'], correct: 0 }
        ]
    }
];

export const PREVIEW_PLACEMENT_QUESTIONS = [
    { id: 'pq_1', category: 'vocab', type: 'mcq', question: 'Apa arti dari kata 「学生」(がくせい)?', options: ['Guru', 'Pelajar / Mahasiswa', 'Dokter', 'Karyawan'], correct: 1 },
    { id: 'pq_2', category: 'grammar', type: 'mcq', question: 'Pilih partikel yang tepat: 私 ___ 日本人です。', options: ['を', 'に', 'は', 'で'], correct: 2 },
    { id: 'pq_3', category: 'kanji', type: 'mcq', question: 'Bagaimana cara baca kanji 「日本」?', options: ['にほん (Nihon)', 'にちほん (Nichihon)', 'ほんじつ (Honjitsu)', 'ひもと (Himoto)'], correct: 0 },
    { id: 'pq_4', category: 'grammar', type: 'mcq', question: 'Pilih partikel objek yang tepat: ご飯 ___ 食べます。', options: ['が', 'は', 'を', 'へ'], correct: 2 },
    { id: 'pq_5', category: 'vocab', type: 'fill', question: 'Tulis romaji dari 「ありがとう」 (Terima kasih):', correct: 'arigatou' },
    { id: 'pq_6', category: 'kanji', type: 'mcq', question: 'Apa arti dari kanji 「水」 (みず)?', options: ['Api', 'Angin', 'Tanah', 'Air'], correct: 3 }
];

export const PREVIEW_SRS_ITEMS = [
    { node_id: 'v_watashi', node_type: 'vocab', label: '私', reading: 'わたし (watashi)', meaning: 'Saya', interval_days: 1 },
    { node_id: 'g_wa', node_type: 'grammar', label: 'は (wa)', reading: 'wa', meaning: 'Partikel penanda topik', interval_days: 2 },
    { node_id: 'k_nichi', node_type: 'kanji', label: '日', reading: 'にち / ひ', meaning: 'Hari / Matahari', interval_days: 3 },
    { node_id: 'k_hon', node_type: 'kanji', label: '本', reading: 'ほん', meaning: 'Buku / Asal', interval_days: 1 }
];

/**
 * Generate a realistic AI Tutor response + Knowledge Graph metadata + Verification Accuracy
 * for the interactive Portfolio Preview.
 */
export function generatePreviewAIResponse(query, mode = 'study') {
    const q = (query || '').toLowerCase().trim();

    // Voice / Kaiwa speaking mode
    if (mode === 'voice') {
        if (q.includes('nama') || q.includes('namae') || q.includes('watashi') || q.includes('クリス') || q.includes('krisna')) {
            return {
                sentences: [
                    'はじめまして！とても上手ですね！',
                    'お名前を教えてくれてありがとうございます。日本語の勉強、一緒に頑張りましょうね！'
                ],
                metadata: {
                    vocab: [
                        { word: 'はじめまして', reading: 'hajimemashite', meaning: 'Salam kenal' },
                        { word: '上手', reading: 'jouzu', meaning: 'Mahir / Bagus' }
                    ],
                    grammar: [{ pattern: '〜てくれてありがとう', explanation: 'Terima kasih sudah melakukan ~ untukku' }],
                    suggestions: ['好きな食べ物は何ですか？', '毎日日本語を勉強しますか？']
                },
                accuracy: {
                    pct: 100, verified: 2, total: 2,
                    facts_detail: [
                        { match: true, type: 'Vocab', subject: 'はじめまして', props: ['hajimemashite', 'Salam kenal'], matched_prop: 'Salam kenal' },
                        { match: true, type: 'Vocab', subject: '上手', props: ['jouzu', 'Mahir'], matched_prop: 'Mahir' }
                    ]
                }
            };
        }
        return {
            sentences: [
                'なるほど、そうですね！とてもいい発音ですよ。',
                'もう少し日本語で話してみましょうか？好きな趣味や食べ物について教えてください！'
            ],
            metadata: {
                vocab: [
                    { word: '発音', reading: 'hatsuon', meaning: 'Pelafalan' },
                    { word: '趣味', reading: 'shumi', meaning: 'Hobi' }
                ],
                grammar: [{ pattern: '〜てみましょう', explanation: 'Mari kita coba melakukan ~' }],
                suggestions: ['私の趣味はアニメを見ることです', '日本の食べ物が好きです']
            },
            accuracy: {
                pct: 100, verified: 2, total: 2,
                facts_detail: [
                    { match: true, type: 'Vocab', subject: '趣味', props: ['shumi', 'Hobi'], matched_prop: 'Hobi' },
                    { match: true, type: 'Grammar', subject: '〜てみましょう', props: ['Ajakan sopan'], matched_prop: 'Ajakan sopan' }
                ]
            }
        };
    }

    // Topic: Partikel は vs が
    if (q.includes('は') || q.includes('が') || q.includes('partikel') || q.includes('wa') || q.includes('ga')) {
        return {
            sentences: [
                'こんにちは！質問ありがとうございます。Partikel **は (wa)** dan **が (ga)** adalah dasar paling penting di JLPT N5.',
                '• **は (wa)** menandai **topik** kalimat (informasi umum yang sudah diketahui). Contoh: 「私は学生です」(Watashi wa gakusei desu — Tentang saya, saya adalah pelajar).',
                '• **が (ga)** menandai **subjek** baru atau penekanan khusus, serta dipakai untuk kata sifat kesukaan seperti 好き (suki). Contoh: 「日本語が好きです」(Nihongo ga suki desu — Saya suka bahasa Jepang).'
            ],
            metadata: {
                vocab: [
                    { word: '私', reading: 'わたし', meaning: 'Saya' },
                    { word: '学生', reading: 'がくせい', meaning: 'Pelajar' },
                    { word: '好き', reading: 'すき', meaning: 'Suka' }
                ],
                grammar: [
                    { pattern: 'A は B です', explanation: 'A adalah B (topik kalimat)' },
                    { pattern: 'X が 好きです', explanation: 'Menyatakan menyukai X' }
                ],
                suggestions: ['Apa bedanya partikel に dan で?', 'Buatkan contoh kalimat pakai は dan が', 'Bagaimana cara perkenalan diri?']
            },
            accuracy: {
                pct: 100, verified: 3, total: 3,
                facts_detail: [
                    { match: true, type: 'Grammar', subject: 'は (wa)', props: ['Topik kalimat'], matched_prop: 'Topik kalimat' },
                    { match: true, type: 'Grammar', subject: 'が (ga)', props: ['Subjek / Penekanan'], matched_prop: 'Subjek / Penekanan' },
                    { match: true, type: 'Vocab', subject: '学生', props: ['がくせい', 'Pelajar'], matched_prop: 'がくせい' }
                ]
            }
        };
    }

    // Topic: Perkenalan diri / Salam
    if (q.includes('perkenalan') || q.includes('jikoshoukai') || q.includes('halo') || q.includes('hai') || q.includes('konnichiwa') || q.includes('こんにちは') || q.includes('pagi') || q.includes('ohayou')) {
        return {
            sentences: [
                'こんにちは！元気ですか？(Konnichiwa! Genki desu ka?) ✨',
                'Untuk perkenalan diri (自己紹介 / Jikoshoukai) dalam bahasa Jepang yang sopan, kamu bisa gunakan pola ini:',
                '「はじめまして。私は [Nama] です。インドネシアから来ました。よろしくお願いします。」(Salam kenal. Saya [Nama]. Saya berasal dari Indonesia. Mohon bantuannya.)'
            ],
            metadata: {
                vocab: [
                    { word: '自己紹介', reading: 'じこしょうかい', meaning: 'Perkenalan diri' },
                    { word: 'はじめまして', reading: 'hajimemashite', meaning: 'Salam kenal' },
                    { word: 'よろしくお願います', reading: 'yoroshiku onegaishimasu', meaning: 'Mohon bantuannya' }
                ],
                grammar: [
                    { pattern: '〜から来ました', explanation: 'Berasal dari ~ (tempat/negara)' },
                    { pattern: '私は〜です', explanation: 'Saya adalah ~' }
                ],
                suggestions: ['Jelaskan perbedaan partikel は dan が', 'Bagaimana cara bilang hobi dalam bahasa Jepang?', 'Ajari saya Kanji dasar N5']
            },
            accuracy: {
                pct: 100, verified: 3, total: 3,
                facts_detail: [
                    { match: true, type: 'Vocab', subject: '自己紹介', props: ['じこしょうかい', 'Perkenalan diri'], matched_prop: 'Perkenalan diri' },
                    { match: true, type: 'Vocab', subject: 'はじめまして', props: ['Salam kenal'], matched_prop: 'Salam kenal' },
                    { match: true, type: 'Grammar', subject: '〜から来ました', props: ['Asal tempat'], matched_prop: 'Asal tempat' }
                ]
            }
        };
    }

    // Topic: Kanji
    if (q.includes('kanji') || q.includes('漢字') || q.includes('日') || q.includes('本')) {
        return {
            sentences: [
                'Kanji adalah bagian seru dari JLPT N5! Di Knowledge Graph A.L.I.S.A., setiap kanji punya dua cara baca: **On\'yomi** (bacaan Tionghoa) dan **Kun\'yomi** (bacaan asli Jepang).',
                'Contohnya Kanji **日** (matahari/hari): dibaca **nichi / jitsu** pada kata 「毎日」(mainichi = setiap hari), atau **hi / ka** pada 「日曜日」(nichiyoubi = hari Minggu).',
                'Kalau digabung dengan **本** (buku/asal), jadilah **日本 (Nihon)** yang artinya Jepang — "Negeri Asal Matahari"!'
            ],
            metadata: {
                vocab: [
                    { word: '日本', reading: 'にほん', meaning: 'Jepang' },
                    { word: '毎日', reading: 'まいにち', meaning: 'Setiap hari' },
                    { word: '日曜日', reading: 'にちようび', meaning: 'Hari Minggu' }
                ],
                grammar: [
                    { pattern: 'On\'yomi vs Kun\'yomi', explanation: 'Gabungan kanji biasanya memakai On\'yomi, kanji tunggal memakai Kun\'yomi' }
                ],
                suggestions: ['Apa arti Kanji 学 dan 校?', 'Jelaskan bentuk kata kerja 〜ます', 'Bagaimana cara kerja SRS Review?']
            },
            accuracy: {
                pct: 100, verified: 3, total: 3,
                facts_detail: [
                    { match: true, type: 'Kanji', subject: '日', props: ['Hari', 'Matahari'], matched_prop: 'Matahari' },
                    { match: true, type: 'Kanji', subject: '本', props: ['Buku', 'Asal'], matched_prop: 'Asal' },
                    { match: true, type: 'Vocab', subject: '毎日', props: ['まいにち', 'Setiap hari'], matched_prop: 'Setiap hari' }
                ]
            }
        };
    }

    // Topic: Kata kerja / masu / te-form
    if (q.includes('ます') || q.includes('masu') || q.includes('kata kerja') || q.includes('verb') || q.includes('て') || q.includes('te-form')) {
        return {
            sentences: [
                'Untuk percakapan sopan sehari-hari di level N5, kita menggunakan **bentuk 〜ます (masu-kei)**!',
                'Contoh perubahan dari bentuk kamus ke bentuk sopan: **食べる (taberu)** → **食べます (tabemasu = makan)**, **行く (iku)** → **行きます (ikimasu = pergi)**.',
                'Untuk bentuk lampau cukup ubah akhiran menjadi **〜ました (mashita)**, dan negatif menjadi **〜ません (masen)**.'
            ],
            metadata: {
                vocab: [
                    { word: '食べます', reading: 'たべます', meaning: 'Makan (sopan)' },
                    { word: '行きます', reading: 'いきます', meaning: 'Pergi (sopan)' },
                    { word: '勉強します', reading: 'べんきょうします', meaning: 'Belajar (sopan)' }
                ],
                grammar: [
                    { pattern: 'V-ます / V-ません / V-ました', explanation: 'Konjugasi kata kerja sopan (sekarang, negatif, lampau)' }
                ],
                suggestions: ['Apa itu bentuk 〜て (te-form)?', 'Jelaskan partikel を dan に', 'Contoh kalimat ajakan 〜ましょう']
            },
            accuracy: {
                pct: 100, verified: 3, total: 3,
                facts_detail: [
                    { match: true, type: 'Vocab', subject: '食べます', props: ['たべます', 'Makan'], matched_prop: 'Makan' },
                    { match: true, type: 'Vocab', subject: '行きます', props: ['いきます', 'Pergi'], matched_prop: 'Pergi' },
                    { match: true, type: 'Grammar', subject: '〜ます', props: ['Bentuk sopan'], matched_prop: 'Bentuk sopan' }
                ]
            }
        };
    }

    // Default / General N5 Response
    return {
        sentences: [
            `Pertanyaan yang bagus! 「${query}」 bisa kita pelajari lewat pendekatan **Knowledge Graph JLPT N5** di A.L.I.S.A.`,
            'Di dalam sistem ini, setiap kosakata, kanji, dan tata bahasa saling terhubung agar kamu paham konteks penggunaannya secara alami.',
            'Coba tanyakan topik spesifik seperti **"perbedaan partikel は dan が"**, **"cara perkenalan diri"**, **"kanji dasar N5"**, atau **"kata kerja 〜ます"** untuk melihat verifikasi Knowledge Graph secara langsung!'
        ],
        metadata: {
            vocab: [
                { word: '日本語', reading: 'にほんご', meaning: 'Bahasa Jepang' },
                { word: '勉強', reading: 'べんきょう', meaning: 'Belajar' },
                { word: '質問', reading: 'しつもん', meaning: 'Pertanyaan' }
            ],
            grammar: [
                { pattern: 'N5 Knowledge Graph', explanation: 'Materi terverifikasi oleh Neo4j GraphRAG (Mode Preview Portofolio)' }
            ],
            suggestions: ['Jelaskan partikel は dan が', 'Bagaimana cara perkenalan diri?', 'Ajari saya Kanji dasar N5']
        },
        accuracy: {
            pct: 100, verified: 2, total: 2,
            facts_detail: [
                { match: true, type: 'Vocab', subject: '日本語', props: ['にほんご', 'Bahasa Jepang'], matched_prop: 'にほんご' },
                { match: true, type: 'Vocab', subject: '勉強', props: ['べんきょう', 'Belajar'], matched_prop: 'べんきょう' }
            ]
        }
    };
}
