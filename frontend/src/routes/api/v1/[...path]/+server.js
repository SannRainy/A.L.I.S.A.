import { json } from '@sveltejs/kit';
import {
    PREVIEW_USER_PROFILE,
    PREVIEW_ACHIEVEMENTS,
    PREVIEW_KG_NODES,
    PREVIEW_READING_PASSAGES,
    PREVIEW_PLACEMENT_QUESTIONS,
    PREVIEW_SRS_ITEMS,
    generatePreviewAIResponse
} from '$lib/preview_data.js';

function buildStreakCalendar(days = 90) {
    const calendar = [];
    const now = new Date();
    for (let i = days - 1; i >= 0; i--) {
        const d = new Date(now.getTime() - i * 86400000);
        const dateStr = d.toISOString().split('T')[0];
        const active = i < 7 || (i % 3 === 0);
        calendar.push({
            date: dateStr,
            count: active ? ((i % 4) + 1) : 0,
            xp: active ? ((i % 4) + 1) * 35 : 0,
            minutes: active ? 15 : 0
        });
    }
    return calendar;
}

export async function GET({ params, url }) {
    const path = (params.path || '').replace(/^\/+|\/+$/g, '');

    // User profile & achievements
    if (path.startsWith('user/profile/')) {
        return json(PREVIEW_USER_PROFILE);
    }
    if (path.startsWith('user/achievements/')) {
        return json(PREVIEW_ACHIEVEMENTS);
    }

    // Daily goals & streak
    if (path.startsWith('daily-goals/progress/')) {
        return json({
            status: 'success',
            daily_xp_goal: 100,
            current_xp: 75,
            daily_minutes_goal: 15,
            current_minutes: 12,
            completed: false
        });
    }
    if (path.startsWith('streak/calendar/')) {
        const days = Number(url.searchParams.get('days') || 90);
        return json({
            status: 'success',
            current_streak: 7,
            longest_streak: 14,
            calendar: buildStreakCalendar(days)
        });
    }

    // Mastery & Knowledge Graph
    if (path.startsWith('mastery/')) {
        return json({
            status: 'success',
            kg_available: true,
            mastered_nodes: PREVIEW_USER_PROFILE.mastery_path
                .filter(n => n.status === 'MASTERED' || n.status === 'LEARNED')
                .map(n => n.id),
            nodes: PREVIEW_USER_PROFILE.mastery_path
        });
    }
    if (path.startsWith('learning-path/')) {
        return json({
            status: 'success',
            path: PREVIEW_USER_PROFILE.mastery_path.filter(n => n.status === 'AVAILABLE' || n.status === 'LEARNED')
        });
    }
    if (path.startsWith('kg/node/')) {
        const nodeId = decodeURIComponent(path.replace('kg/node/', ''));
        const found = PREVIEW_KG_NODES[nodeId] || {
            id: nodeId,
            label: nodeId,
            type: 'vocab',
            reading: 'にほんご',
            meaning: 'Materi JLPT N5 (Portfolio Preview)',
            jlpt: 'N5',
            example_jp: '日本語を勉強します。',
            example_id: 'Saya belajar bahasa Jepang.',
            prerequisites: []
        };
        return json({ status: 'success', node: found });
    }
    if (path.startsWith('kg/shortest-path/')) {
        return json({
            status: 'success',
            path: [
                { id: 'v_watashi', label: '私 (watashi)' },
                { id: 'g_wa', label: 'は (Topik)' },
                { id: 'g_masu', label: '〜ます (Sopan)' }
            ]
        });
    }

    // Placement test
    if (path === 'placement/questions') {
        return json({
            status: 'success',
            questions: PREVIEW_PLACEMENT_QUESTIONS,
            total: PREVIEW_PLACEMENT_QUESTIONS.length
        });
    }

    // Reading comprehension
    if (path === 'reading/passages') {
        const level = url.searchParams.get('level');
        const list = level
            ? PREVIEW_READING_PASSAGES.filter(p => p.level === level)
            : PREVIEW_READING_PASSAGES;
        return json({
            status: 'success',
            passages: list.map(p => ({
                id: p.id,
                level: p.level,
                title: p.title,
                translation: p.translation,
                question_count: p.questions.length
            }))
        });
    }
    if (path.startsWith('reading/passage/')) {
        const id = path.replace('reading/passage/', '');
        const passage = PREVIEW_READING_PASSAGES.find(p => p.id === id);
        if (!passage) return json({ status: 'error', detail: 'Passage not found' }, { status: 404 });
        return json({ status: 'success', passage });
    }

    // SRS Review
    if (path.startsWith('srs/due/')) {
        return json({
            status: 'success',
            items: PREVIEW_SRS_ITEMS
        });
    }

    return json({ status: 'success', preview: true, path });
}

export async function POST({ params, request }) {
    const path = (params.path || '').replace(/^\/+|\/+$/g, '');

    // SSE Streaming AI Chat Endpoint
    if (path === 'chat') {
        let body = {};
        try {
            body = await request.json();
        } catch {
            body = {};
        }

        const aiResp = generatePreviewAIResponse(body.query || '', body.mode || 'study');
        const encoder = new TextEncoder();

        const stream = new ReadableStream({
            async start(controller) {
                const sendEvent = (obj) => {
                    controller.enqueue(encoder.encode(`data: ${JSON.stringify(obj)}\n\n`));
                };

                sendEvent({ type: 'metadata', ...aiResp.metadata });

                for (let i = 0; i < aiResp.sentences.length; i++) {
                    if (i > 0) await new Promise(r => setTimeout(r, 150));
                    sendEvent({ type: 'sentence', content: aiResp.sentences[i] + '\n\n', audio: null });
                }

                await new Promise(r => setTimeout(r, 100));
                sendEvent({ type: 'done', accuracy: aiResp.accuracy });
                controller.close();
            }
        });

        return new Response(stream, {
            headers: {
                'Content-Type': 'text/event-stream',
                'Cache-Control': 'no-cache',
                Connection: 'keep-alive'
            }
        });
    }

    // Parse JSON for other POST endpoints
    let body = {};
    const contentType = request.headers.get('content-type') || '';
    if (contentType.includes('application/json')) {
        try {
            body = await request.json();
        } catch {
            body = {};
        }
    }

    // AI Quest Correction
    if (path === 'quest/ai-correction') {
        const { question = '', grammar_focus = '', user_answer = '', correct_answer = '' } = body;
        const feedback =
            `Jawabanmu "${user_answer || '(kosong)'}" masih kurang tepat, yang benar adalah **${correct_answer}**.\n\n` +
            (grammar_focus
                ? `💡 **Fokus Materi (${grammar_focus}):** Perhatikan konteks kalimat "${question}". Pastikan pola/partikel sesuai dengan fungsi gramatikalnya dalam JLPT N5.`
                : `💡 **Tips A.L.I.S.A.:** Perhatikan arti dan pola kalimat pada soal "${question}". Coba ulangi ucapkan "${correct_answer}" agar semakin terbiasa!`);

        return json({
            status: 'success',
            feedback,
            audio_url: null
        });
    }

    // Placement submit
    if (path === 'placement/submit') {
        const answers = body.answers || [];
        const total = answers.length || 1;
        const correctCount = answers.filter(a => a.is_correct).length;
        const pct = Math.round((correctCount / total) * 100);
        const estimated_level = pct >= 80 ? 'N5 Intermediate' : pct >= 50 ? 'N5 Basic' : 'Absolute Beginner';
        return json({
            status: 'success',
            result: {
                total_score: correctCount,
                total_questions: total,
                percentage: pct,
                estimated_level,
                category_scores: { kanji: pct, vocab: pct, grammar: pct },
                mastered_levels: pct >= 70 ? ['quest_1', 'quest_2'] : []
            }
        });
    }

    if (path.startsWith('placement/reset/')) {
        return json({ status: 'success', message: 'Placement reset (preview)' });
    }

    // Reading submit
    if (path === 'reading/submit') {
        const answers = body.comprehension_answers || [];
        const total = answers.length || 1;
        const correct = answers.filter(a => a.is_correct).length;
        const score = Math.round((correct / total) * 100);
        return json({
            status: 'success',
            comprehension_score: score,
            correct_answers: correct,
            total_questions: total,
            xp_earned: Math.max(10, Math.round(score / 10))
        });
    }

    // Transcribe fallback
    if (path === 'transcribe') {
        return json({
            status: 'preview',
            text: 'はじめまして、よろしくおねがいします',
            transcript: 'はじめまして、よろしくおねがいします'
        });
    }

    // Auth / SRS / Quest / Mastery generic success
    return json({ status: 'success', preview: true, synced: (body.kanji_ids || []).length });
}

export async function PUT({ params }) {
    return json({ status: 'success', preview: true, path: params.path });
}
