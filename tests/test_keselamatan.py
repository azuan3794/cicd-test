"""Ujian pengimbas keselamatan.

Kunci contoh dibina masa run (lihat `fake`) supaya fail ini sendiri tak mengandungi corak rahsia.
"""
import base64
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "skills", "semak-cicd-test", "scripts", "keselamatan.py")
spec = importlib.util.spec_from_file_location("keselamatan", SCRIPT)
k = importlib.util.module_from_spec(spec)
spec.loader.exec_module(k)

CHECKS = ("rahsia", "mungkin_rahsia", "env_dijejak", "tanpa_rls", "polisi_terbuka", "storan_awam",
          "endpoint_tanpa_auth", "ai_tanpa_had", "ai_di_front_end")


def fake(prefix, n, ch="a"):
    return prefix + ch * n


def jwt(role):
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return ".".join([part({"alg": "HS256", "typ": "JWT"}), part({"role": role, "iss": "supabase"}), "s" * 43])


def write(root, files):
    for rel, text in files.items():
        full = os.path.join(root, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(text)


def scan(files, **kw):
    with tempfile.TemporaryDirectory() as root:
        write(root, files)
        return k.scan(root, **kw)


class Rahsia(unittest.TestCase):
    def test_setiap_jenis_kunci(self):
        keys = {
            "Stripe secret key": fake("sk_" + "live_", 24),
            "Stripe secret key (test)": fake("sk_" + "test_", 24),
            "Stripe webhook secret": fake("wh" + "sec_", 32),
            "Anthropic key": fake("sk-" + "ant-", 40),
            "OpenAI key": fake("sk-" + "proj-", 40),
            "Google API key": fake("AI" + "za", 35, "B"),
            "AWS access key": fake("AK" + "IA", 16, "A"),
            "GitHub token": fake("gh" + "p_", 36),
            "Slack token": fake("xo" + "xb-", 20, "1"),
            "Private key": "-----BEGIN " + "RSA PRIVATE KEY-----",
            "Supabase service_role key": jwt("service_role"),
        }
        for label, value in keys.items():
            r = scan({"src/config.ts": f"// x\nconst v = '{value}';\n"})
            self.assertEqual(len(r["rahsia"]), 1, label)
            self.assertTrue(r["rahsia"][0].startswith(f"src/config.ts:2 ({label}"), r["rahsia"])
            self.assertNotIn(value, k.report(r) + json.dumps(r), label)

    def test_kunci_awam_dan_nama_biasa_tak_dikira(self):
        r = scan({
            "src/config.ts": f'const pk = "{fake("pk_" + "live_", 24)}"; const anon = "{jwt("anon")}";',
            "src/spin.css": ".sk-folding-cube-container-wrapper-element-with-long-name { color: red }",
            "src/env.ts": "const k = import.meta.env.VITE_SUPABASE_ANON_KEY; const u = process.env.STRIPE_SECRET_KEY;",
            ".env.example": "API_KEY=your-api-key-goes-here-1234567890",
            "src/i18n.ts": 'const password = "Kata laluan mesti sekurang-kurangnya 12 aksara";',
        })
        for key in CHECKS:
            self.assertEqual(r[key], [], key)

    def test_rahsia_dengan_awalan_awam(self):
        r = scan({"src/a.ts": "const s = import.meta.env.VITE_STRIPE_" + "SECRET_KEY;"})
        self.assertEqual(len(r["rahsia"]), 1)

    def test_nilai_tetap_ialah_mungkin_sahaja(self):
        r = scan({"src/a.py": 'api_key = ' + '"q8Zk2mVx7Lp0Wn4Tb6Yc1Rd9"'})
        self.assertEqual(r["rahsia"], [])
        self.assertEqual(len(r["mungkin_rahsia"]), 1)
        self.assertEqual(k.certain(r), [])

    def test_kunci_dalam_folder_test_diturunkan(self):
        r = scan({"tests/certs/server.key": "-----BEGIN " + "PRIVATE KEY-----"})
        self.assertEqual(r["rahsia"], [])
        self.assertIn("mungkin data ujian", r["mungkin_rahsia"][0])

    def test_fail_binari_dan_besar_tak_merosakkan(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "blob.ts"), "wb") as fh:
                fh.write(b"\x00\x01\xff" * 100)
            with open(os.path.join(root, "big.js"), "wb") as fh:
                fh.write(b"a" * (k.MAX_BYTES + 1))
            with open(os.path.join(root, "latin.py"), "wb") as fh:
                fh.write(b"# caf\xe9\nx = 1\n")
            self.assertEqual(k.certain(k.scan(root)), [])


class Database(unittest.TestCase):
    def test_jadual_tanpa_rls(self):
        r = scan({"db/1.sql": "create table public.users (id int);\ncreate table orders (id int);",
                  "db/2.sql": 'ALTER TABLE "users" ENABLE ROW LEVEL SECURITY;'})
        self.assertEqual(r["tanpa_rls"], ["db/1.sql:2 (jadual orders)"])

    def test_komen_dan_skema_sistem_diabaikan(self):
        r = scan({"db/1.sql": "-- create table ghost (id int);\n/* create table ghost2 (id int); */\n"
                              "create table auth.copy (id int);"})
        self.assertEqual(r["tanpa_rls"], [])

    def test_polisi_terbuka(self):
        r = scan({"db/1.sql": "create policy p on t for select using ( true );",
                  "firestore.rules": "match /users/{id} { allow read, write: if true; }",
                  "database.rules.json": '{"rules": {".read": true, ".write": "auth != null"}}'})
        self.assertEqual(len(r["polisi_terbuka"]), 3)

    def test_polisi_ketat_tak_dikira(self):
        r = scan({"db/1.sql": "create policy p on t using (auth.uid() = user_id);",
                  "firestore.rules": "allow read: if request.auth.uid == id;",
                  "database.rules.json": '{"rules": {".read": "auth != null"}}'})
        self.assertEqual(r["polisi_terbuka"], [])

    def test_database_hos_tanpa_sql_ialah_semak_manual(self):
        r = scan({"package.json": '{"dependencies":{"@supabase/supabase-js":"2"}}'})
        self.assertIn("| 1. Database terbuka | Semak manual |", k.report(r))


class Storan(unittest.TestCase):
    def test_bucket_awam(self):
        r = scan({"src/a.ts": "await supabase.storage.createBucket('uploads', { public: true })",
                  "infra/main.tf": 'acl = "public-read"',
                  "db/1.sql": "insert into storage.buckets (id, name, public) values ('a', 'a', true);"})
        self.assertEqual(len(r["storan_awam"]), 3)

    def test_bucket_private(self):
        r = scan({"src/a.ts": "await supabase.storage.createBucket('uploads', { public: false })",
                  "db/1.sql": "insert into storage.buckets (id, name, public) values ('a', 'a', false);"})
        self.assertEqual(r["storan_awam"], [])


class Login(unittest.TestCase):
    def test_endpoint_tanpa_auth(self):
        r = scan({"app/api/users/route.ts": "export async function GET() { return Response.json(await db.users.findMany()) }",
                  "server.js": 'app.get("/admin", (req, res) => res.json(rows))',
                  "main.py": '@app.get("/items")\ndef items(): return rows'})
        self.assertEqual(sorted(r["endpoint_tanpa_auth"]), ["app/api/users/route.ts", "main.py", "server.js"])

    def test_endpoint_dengan_auth_ialah_semak_manual(self):
        r = scan({"app/api/users/route.ts": "export async function GET() { const s = await getServerSession(); if (!s) return new Response(null, {status: 401}) }"})
        self.assertEqual(r["endpoint_tanpa_auth"], [])
        self.assertIn("| 3. Login boleh dilangkau | Semak manual |", k.report(r))

    def test_kod_klien_bukan_endpoint(self):
        r = scan({"src/api/client.ts": "export default async function getUsers() { return fetch('/api/users') }",
                  "src/functions/sum.ts": "export default function sum(a: number, b: number) { return a + b }"})
        self.assertEqual(r["endpoint"], 0)


class HadKadar(unittest.TestCase):
    def test_ai_tanpa_had(self):
        r = scan({"api/chat.ts": "export default async function h() { await new OpenAI().chat.completions.create({}) }",
                  "src/ui.ts": 'import { throttle } from "lodash";'})
        self.assertEqual(r["ai_tanpa_had"], ["api/chat.ts"])

    def test_ai_dengan_had(self):
        r = scan({"api/chat.ts": "const c = new Anthropic(); const limiter = rateLimit({ max: 20 })"})
        self.assertEqual(r["ai_tanpa_had"], [])

    def test_ai_terus_dari_front_end(self):
        r = scan({"src/App.tsx": 'fetch("https://api.openai.com/v1/chat/completions")'})
        self.assertEqual(r["ai_di_front_end"], ["src/App.tsx"])
        self.assertTrue(k.certain(r))


class GitDanCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.git("init", "-q")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@t.invalid",
                        "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)

    def cli(self, *args):
        return subprocess.run(["python3", SCRIPT, *args], capture_output=True, text=True)

    def test_env_dijejak_dan_kunci_dalam_sejarah(self):
        secret = fake("sk_" + "live_", 24)
        write(self.root, {".env": "DEBUG=1", ".env.example": "DEBUG=", "src/a.ts": f'const k = "{secret}";'})
        self.git("add", "-A")
        self.git("commit", "-qm", "one")
        write(self.root, {"src/a.ts": "const k = process.env.KEY;"})
        self.git("commit", "-qam", "two")
        r = k.scan(self.root, history=True)
        self.assertEqual(r["env_dijejak"], [".env"])
        self.assertEqual(r["rahsia"], [])  # dah dibuang dari fail semasa
        self.assertEqual(len(r["sejarah"]), 1)  # tapi masih dalam sejarah
        self.assertIn("src/a.ts (Stripe secret key)", r["sejarah"][0])
        self.assertNotIn(secret, k.report(r))

    def test_sejarah_abaikan_data_ujian(self):
        write(self.root, {"tests/fixtures/key.txt": fake("sk_" + "live_", 24), "src/a.ts": "export {}"})
        self.git("add", "-A")
        self.git("commit", "-qm", "one")
        r = k.scan(self.root, history=True)
        self.assertEqual(r["sejarah"], [])
        self.assertEqual(k.certain(r), [])

    def test_kod_keluar(self):
        self.assertEqual(self.cli(self.root, "--strict").returncode, 0)
        write(self.root, {"src/a.ts": f'const k = "{fake("sk_" + "live_", 24)}";'})
        self.assertEqual(self.cli(self.root).returncode, 0)
        self.assertEqual(self.cli(self.root, "--strict").returncode, 1)
        self.assertEqual(self.cli(os.path.join(self.root, "tiada")).returncode, 2)
        self.assertNotEqual(self.cli(self.root, "--bogus").returncode, 0)
        json.loads(self.cli(self.root, "--json").stdout)

    def test_bukan_repo_git_tak_merosakkan(self):
        with tempfile.TemporaryDirectory() as plain:
            r = k.scan(plain, history=True)
            self.assertEqual(r["sejarah"], [])


if __name__ == "__main__":
    unittest.main()
