import { createClient } from '@supabase/supabase-js';

// Mengambil variabel dari .env (Vite / SvelteKit context)
// Mendukung format baru Supabase (PUBLISHABLE_KEY) maupun format lama (ANON_KEY)
const supabaseUrl =
    import.meta.env.VITE_SUPABASE_URL ||
    import.meta.env.PUBLIC_SUPABASE_URL;
const supabaseAnonKey =
    import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ||
    import.meta.env.VITE_SUPABASE_ANON_KEY ||
    import.meta.env.PUBLIC_SUPABASE_PUBLISHABLE_KEY ||
    import.meta.env.PUBLIC_SUPABASE_ANON_KEY;

function createMockSupabase() {
    return {
        auth: {
            async getSession() {
                return { data: { session: null }, error: null };
            },
            onAuthStateChange() {
                return { data: { subscription: { unsubscribe() {} } } };
            },
            async signInWithPassword() {
                return {
                    data: { user: null, session: null },
                    error: new Error('Mode Preview Vercel aktif: gunakan "Masuk Demo Interaktif" untuk mencoba semua fitur.')
                };
            },
            async signOut() {
                return { error: null };
            }
        }
    };
}

if (!supabaseUrl || !supabaseAnonKey) {
    console.info('ℹ️ Supabase env tidak diset — menggunakan mock auth untuk Preview Mode.');
}

export const supabase = (supabaseUrl && supabaseAnonKey)
    ? createClient(supabaseUrl, supabaseAnonKey)
    : createMockSupabase();
