"""Ujian pengimbas keselamatan. Kunci contoh dibina masa run supaya tiada 'rahsia' dalam fail ini."""
import importlib.util
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "keselamatan", os.path.join(HERE, "..", "skills", "semak-cicd-test", "scripts", "keselamatan.py"))
k = importlib.util.module_from_spec(spec)
spec.loader.exec_module(k)


def scan(files):
    with tempfile.TemporaryDirectory() as root:
        for rel, text in files.items():
            full = os.path.join(root, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as fh:
                fh.write(text)
        return k.scan(root)


class Keselamatan(unittest.TestCase):
    def test_lima_lubang_dikesan(self):
        key = "sk_" + "live_" + "a" * 24
        r = scan({
            "src/app.ts": f'const KEY = "{key}";',
            "db/schema.sql": "create table public.users (id int);\ncreate policy p on users using (true);",
            "src/storage.ts": "supabase.storage.createBucket('uploads', { public: true })",
            "api/ai.ts": "const c = new OpenAI(); c.chat.completions.create({})",
        })
        self.assertEqual(r["rahsia"], ["src/app.ts:1 (Stripe secret key)"])
        self.assertNotIn(key, k.report(r))
        self.assertEqual(r["tanpa_rls"], ["db/schema.sql:1 (jadual users)"])
        self.assertEqual(r["polisi_terbuka"], ["db/schema.sql:2"])
        self.assertEqual(r["storan_awam"], ["src/storage.ts:1"])
        self.assertEqual(r["ai_tanpa_had"], ["api/ai.ts"])

    def test_tiada_salah_kesan(self):
        r = scan({
            "src/config.ts": 'export const pk = "pk_live_abcdefghijklmnop"; const c = "task-list-component-with-a-long-name";',
            "db/schema.sql": 'CREATE TABLE IF NOT EXISTS "users" (id int);\nALTER TABLE public.users ENABLE ROW LEVEL SECURITY;',
            "src/storage.ts": "supabase.storage.createBucket('uploads', { public: false })",
            "api/ai.ts": "new OpenAI(); const limiter = rateLimit({ max: 20 })",
        })
        for key in ("rahsia", "tanpa_rls", "polisi_terbuka", "storan_awam", "ai_tanpa_had"):
            self.assertEqual(r[key], [], key)


if __name__ == "__main__":
    unittest.main()
