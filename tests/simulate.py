#!/usr/bin/env python3
"""Simulator: bina repo tiruan dengan jawapan yang diketahui, jalankan kedua-dua pengimbas,
dan laporkan setiap tempat ia tersilap.

Guna:  python3 tests/simulate.py [--verbose]
Tulis sim-report/report.md. Keluar dengan kod 1 kalau ada senario gagal.
Kunci contoh dibina masa run supaya fail ini tak mengandungi corak rahsia.
"""
import importlib.util
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "skills", "semak-cicd-test", "scripts")


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


semak, kes = load("semak"), load("keselamatan")
SEMAK_ROWS = ["ci", "unit", "integ", "e2e", "perf"]
KES_ROWS = ["db", "storan", "login", "rahsia", "had"]
ADA, SEPARA, TIADA = "Ada", "Separa", "Tak ada"
SEMAKLAH, MANUAL, BERSIH = "Perlu semak", "Semak manual", "Tiada tanda"


def fake(prefix, n=24, ch="a"):
    return prefix + ch * n


STRIPE = fake("sk_" + "live_")
GH_PUSH = "on: [push, pull_request]\njobs:\n  t:\n    runs-on: ubuntu-latest\n    steps:\n      - run: "
PKG = '{"name":"app","scripts":{"test":"%s"},"devDependencies":{%s}}'
SCENARIOS = []


def sc(name, files, semak=None, kes=None, strict=None, git=False, ignored=()):
    SCENARIOS.append(dict(name=name, files=files, semak=semak or {}, kes=kes or {}, strict=strict, git=git, ignored=ignored))


# ───────────────────────── Lapisan test & CI ─────────────────────────
sc("Next.js: Jest + Playwright + Actions", {
    ".github/workflows/ci.yml": GH_PUSH + "npm test && npx playwright test\n",
    "package.json": PKG % ("jest", '"jest":"29","@playwright/test":"1"'),
    "src/lib/sum.test.ts": "test('x', () => {})",
    "e2e/login.spec.ts": 'import { test } from "@playwright/test";',
}, semak=dict(ci=ADA, unit=ADA, integ=TIADA, e2e=ADA, perf=TIADA))

sc("Django: tests.py + manage.py test", {
    ".github/workflows/ci.yml": GH_PUSH + "python manage.py test\n",
    "shop/tests.py": "from django.test import TestCase\nclass T(TestCase):\n    def test_a(self): pass",
    "shop/models.py": "class A: pass", "manage.py": "import django",
}, semak=dict(ci=ADA, unit=ADA))

sc("Rails: RSpec + Minitest", {
    ".github/workflows/ci.yml": GH_PUSH + "bundle exec rspec\n",
    "spec/models/user_spec.rb": "RSpec.describe User do; end",
    "test/models/user_test.rb": "class UserTest < ActiveSupport::TestCase; end",
    "Gemfile": 'gem "rspec-rails"',
}, semak=dict(ci=ADA, unit=ADA))

sc("Rails: bin/rails test", {
    ".github/workflows/ci.yml": GH_PUSH + "bin/rails test\n",
    "test/models/user_test.rb": "class UserTest < ActiveSupport::TestCase; end",
}, semak=dict(ci=ADA, unit=ADA))

sc("Go: test + benchmark", {
    ".github/workflows/ci.yml": GH_PUSH + "go test ./...\n",
    "pkg/sum.go": "package pkg", "go.mod": "module x",
    "pkg/sum_test.go": "package pkg\nfunc TestSum(t *testing.T) {}\nfunc BenchmarkSum(b *testing.B) {}",
}, semak=dict(ci=ADA, unit=ADA, perf=ADA))

sc("Rust: test inline dalam src", {
    ".github/workflows/ci.yml": GH_PUSH + "cargo test --all\n",
    "Cargo.toml": '[package]\nname = "x"',
    "src/lib.rs": "pub fn add(a: i32, b: i32) -> i32 { a + b }\n#[cfg(test)]\nmod tests {\n    #[test]\n    fn it_works() {}\n}",
}, semak=dict(ci=ADA, unit=ADA))

sc("Java Maven dengan flag", {
    ".github/workflows/ci.yml": GH_PUSH + "mvn -B verify --file pom.xml\n",
    "pom.xml": "<project><artifactId>junit</artifactId></project>",
    "src/main/java/App.java": "class App {}",
    "src/test/java/AppTest.java": "class AppTest {}",
}, semak=dict(ci=ADA, unit=ADA))

sc("Gradle build", {
    ".github/workflows/ci.yml": GH_PUSH + "./gradlew build\n",
    "build.gradle.kts": 'dependencies { testImplementation("junit:junit:4.13") }',
    "app/src/test/java/AppTest.kt": "class AppTest", "app/src/main/java/App.kt": "class App",
}, semak=dict(ci=ADA, unit=ADA))

sc("PHP: PHPUnit melalui composer", {
    ".github/workflows/ci.yml": GH_PUSH + "composer test\n",
    "composer.json": '{"require-dev":{"phpunit/phpunit":"^10"},"scripts":{"test":"phpunit"}}',
    "tests/UserTest.php": "<?php class UserTest extends TestCase {}", "src/User.php": "<?php class User {}",
}, semak=dict(ci=ADA, unit=ADA))

sc(".NET: projek Tests", {
    ".github/workflows/ci.yml": GH_PUSH + "dotnet test\n",
    "App/App.cs": "class App {}", "App.Tests/SumTests.cs": "public class SumTests {}",
}, semak=dict(ci=ADA, unit=ADA))

sc("Monorepo pnpm: pnpm -r test", {
    ".github/workflows/ci.yml": GH_PUSH + "pnpm -r test\n",
    "packages/a/src/a.test.ts": "import { test } from 'vitest'",
    "packages/a/package.json": PKG % ("vitest run", '"vitest":"1"'),
}, semak=dict(ci=ADA, unit=ADA))

sc("Monorepo turbo", {
    ".github/workflows/ci.yml": GH_PUSH + "npx turbo run test\n",
    "apps/web/src/a.test.ts": "import { test } from 'vitest'",
}, semak=dict(ci=ADA, unit=ADA))

sc("Yarn workspaces", {
    ".github/workflows/ci.yml": GH_PUSH + "yarn workspaces run test\n",
    "packages/a/a.test.js": "test('x', () => {})",
}, semak=dict(ci=ADA, unit=ADA))

sc("Deno: _test.ts + deno test", {
    ".github/workflows/ci.yml": GH_PUSH + "deno test -A\n",
    "sum.ts": "export const sum = 1", "sum_test.ts": "Deno.test('x', () => {})",
}, semak=dict(ci=ADA, unit=ADA))

sc("Python: nox", {
    ".github/workflows/ci.yml": GH_PUSH + "nox -s tests\n",
    "noxfile.py": "import nox", "tests/test_a.py": "def test_a(): pass", "app/a.py": "x = 1",
}, semak=dict(ci=ADA, unit=ADA))

sc("Elixir: mix test", {
    ".github/workflows/ci.yml": GH_PUSH + "mix test\n",
    "lib/app.ex": "defmodule App do end", "test/app_test.exs": "defmodule AppTest do end",
}, semak=dict(ci=ADA, unit=ADA))

sc("Flutter: unit + integration_test", {
    ".github/workflows/ci.yml": GH_PUSH + "flutter test\n",
    "lib/main.dart": "void main() {}", "test/widget_test.dart": "void main() {}",
    "integration_test/app_test.dart": "void main() {}", "pubspec.yaml": "name: app",
}, semak=dict(ci=ADA, unit=ADA, e2e=ADA))

sc("Cypress: fail .cy.ts", {
    ".github/workflows/ci.yml": GH_PUSH + "npx cypress run\n",
    "cypress/e2e/login.cy.ts": "cy.visit('/')", "src/app.ts": "export {}",
}, semak=dict(ci=ADA, unit=TIADA, e2e=ADA))

sc("Lighthouse CI + k6", {
    ".github/workflows/ci.yml": GH_PUSH + "npx lhci autorun && k6 run perf/load.js\n",
    "lighthouserc.js": "module.exports = {}", "perf/load.js": 'import http from "k6/http";', "src/app.js": "x",
}, semak=dict(ci=ADA, perf=ADA))

sc("CI lint dan build sahaja", {
    ".github/workflows/ci.yml": GH_PUSH + "npm run lint && npm run build\n",
    "src/a.test.ts": "import { test } from 'vitest'",
}, semak=dict(ci=SEPARA, unit=ADA))

sc("CI jalankan npm test tapi tiada test langsung", {
    ".github/workflows/ci.yml": GH_PUSH + "npm test\n",
    "package.json": '{"scripts":{"test":"echo \\"Error: no test specified\\" && exit 1"}}',
    "src/app.js": "console.log(1)",
}, semak=dict(ci=SEPARA, unit=TIADA))

sc("Workflow manual sahaja", {
    ".github/workflows/ci.yml": "on:\n  workflow_dispatch:\njobs:\n  t:\n    steps:\n      - run: pytest\n",
    "tests/test_a.py": "def test_a(): pass",
}, semak=dict(ci=SEPARA, unit=ADA))

sc("Test ada, CI tiada, Vercel auto-deploy", {
    "vercel.json": "{}", "src/a.test.ts": "import { test } from 'vitest'",
}, semak=dict(ci=TIADA, unit=ADA))

sc("GitLab CI", {
    ".gitlab-ci.yml": "test:\n  script:\n    - pytest -q\n", "tests/test_a.py": "def test_a(): pass",
}, semak=dict(ci=ADA, unit=ADA))

sc("CircleCI", {
    ".circleci/config.yml": "jobs:\n  build:\n    steps:\n      - run: npm test\n", "test/a.js": "it('x', () => {})",
}, semak=dict(ci=ADA, unit=ADA))

sc("Mocha: folder test tanpa akhiran .test", {
    "test/user.js": "describe('user', () => {})", "lib/user.js": "module.exports = {}",
}, semak=dict(unit=ADA))

sc("Integration: testcontainers + supertest", {
    "src/api.integration.test.ts": 'import request from "supertest";',
    "tests/integration/test_db.py": "from testcontainers.postgres import PostgresContainer",
}, semak=dict(integ=ADA, unit=TIADA))

sc("Android: test + androidTest", {
    "app/src/test/java/SumTest.kt": "class SumTest", "app/src/androidTest/java/LoginTest.kt": "class LoginTest",
    "app/src/main/java/App.kt": "class App",
}, semak=dict(unit=ADA, e2e=ADA))

sc("Repo dokumen sahaja", {"README.md": "# Nota", "docs/guide.md": "teks"},
   semak=dict(ci=TIADA, unit=TIADA, integ=TIADA, e2e=TIADA, perf=TIADA))

sc("Nama mengelirukan tapi bukan test", {
    "src/performance.ts": "export const now = () => performance.now();",
    "src/contest/latest.ts": "export const attest = 1",
    "src/spec/openapi.ts": "export const spec = {}",
    "src/testimonials/Card.tsx": "export default function Card() { return null }",
    "src/benchmarks-page/index.tsx": "export default function Page() { return null }",
    "scripts/e2e-encryption.ts": "export function encrypt() {}",
}, semak=dict(unit=TIADA, integ=TIADA, e2e=TIADA, perf=TIADA))

# ───────────────────────── Keselamatan ─────────────────────────
SUPA_PKG = '{"dependencies":{"@supabase/supabase-js":"2","next":"14"}}'
sc("Supabase selamat", {
    "package.json": SUPA_PKG,
    "supabase/migrations/1.sql": "create table public.profiles (id uuid, user_id uuid);\n"
                                 "alter table public.profiles enable row level security;\n"
                                 "create policy own on public.profiles using (auth.uid() = user_id);\n"
                                 "insert into storage.buckets (id, name, public) values ('docs', 'docs', false);",
    "app/api/chat/route.ts": "import { Ratelimit } from '@upstash/ratelimit';\nexport async function POST(req) {\n"
                             "  const { data: { user } } = await supabase.auth.getUser();\n  if (!user) return new Response(null, { status: 401 });\n"
                             "  return new OpenAI({ apiKey: process.env.OPENAI_API_KEY }).chat.completions.create({});\n}",
    "src/lib/supabase.ts": "createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!)",
}, kes=dict(db=BERSIH, storan=BERSIH, login=MANUAL, rahsia=BERSIH, had=BERSIH), strict=0)

sc("Supabase: kelima-lima lubang", {
    "package.json": SUPA_PKG,
    "supabase/migrations/1.sql": "create table public.profiles (id uuid);\n"
                                 "insert into storage.buckets (id, name, public) values ('ids', 'ids', true);",
    "app/api/chat/route.ts": "export async function POST(req) { return new OpenAI().chat.completions.create({}) }",
    "src/lib/stripe.ts": f'export const stripe = new Stripe("{STRIPE}");',
}, kes=dict(db=SEMAKLAH, storan=SEMAKLAH, login=SEMAKLAH, rahsia=SEMAKLAH, had=SEMAKLAH), strict=1)

sc("RLS dihidupkan kemudian dimatikan", {
    "db/1.sql": "create table notes (id int);\nalter table notes enable row level security;",
    "db/2.sql": "alter table notes disable row level security;",
}, kes=dict(db=SEMAKLAH), strict=1)

sc("RLS gaya pg_dump", {
    "db/schema.sql": 'CREATE TABLE public."Profiles" (id uuid);\nALTER TABLE ONLY public."Profiles" ENABLE ROW LEVEL SECURITY;\n'
                     'CREATE POLICY own ON public."Profiles" USING ((auth.uid() = id));',
}, kes=dict(db=BERSIH), strict=0)

sc("Supabase tanpa migration dalam repo", {"package.json": SUPA_PKG, "src/a.ts": "export {}"},
   kes=dict(db=MANUAL))

sc("Firebase: test mode (tarikh luput)", {
    "firebase.json": '{"firestore":{"rules":"firestore.rules"}}',
    "firestore.rules": "service cloud.firestore {\n match /databases/{db}/documents {\n  match /{document=**} {\n"
                       "   allow read, write: if request.time < timestamp.date(2027, 1, 1);\n  }\n }\n}",
}, kes=dict(db=SEMAKLAH))

sc("Firebase: allow tanpa syarat", {
    "firestore.rules": "match /users/{id} {\n  allow read, write;\n}",
}, kes=dict(db=SEMAKLAH))

sc("Firebase: storage.rules terbuka", {
    "storage.rules": "service firebase.storage {\n match /b/{bucket}/o {\n  match /{allPaths=**} {\n   allow read, write: if true;\n  }\n }\n}",
}, kes=dict(storan=SEMAKLAH, db=BERSIH))

sc("Firebase selamat", {
    "firestore.rules": "match /users/{id} {\n  allow read, write: if request.auth != null && request.auth.uid == id;\n}",
    "storage.rules": "match /u/{id}/{f} {\n  allow read, write: if request.auth.uid == id;\n}",
}, kes=dict(db=BERSIH, storan=BERSIH))

sc("S3 dan GCS awam", {
    "infra/s3.ts": "new PutObjectCommand({ Bucket: b, Key: k, ACL: 'public-read' })",
    "infra/gcs.tf": 'resource "google_storage_bucket_iam_member" "m" {\n  member = "allUsers"\n}',
}, kes=dict(storan=SEMAKLAH), strict=1)

sc("Express: route berasingan, auth dipasang global", {
    "app.js": 'const app = express();\napp.use("/api", requireAuth, usersRouter);\napp.listen(3000);',
    "routes/users.js": 'router.get("/", (req, res) => res.json(rows));\nmodule.exports = router;',
}, kes=dict(login=MANUAL))

sc("Express tanpa auth", {
    "server.js": 'const app = express();\napp.get("/admin/users", (req, res) => res.json(rows));\napp.listen(3000);',
}, kes=dict(login=SEMAKLAH))

sc("FastAPI dengan Depends", {
    "main.py": '@app.get("/items")\ndef items(user = Depends(get_current_user)):\n    return rows',
}, kes=dict(login=MANUAL))

sc("Flask tanpa auth", {"app.py": '@app.route("/admin")\ndef admin():\n    return rows'}, kes=dict(login=SEMAKLAH))

sc("Django views tanpa auth", {
    "shop/views.py": "from django.http import JsonResponse\ndef orders(request):\n    return JsonResponse(list(Order.objects.values()), safe=False)",
    "shop/urls.py": 'urlpatterns = [path("orders/", views.orders)]',
}, kes=dict(login=SEMAKLAH))

sc("Django views dengan login_required", {
    "shop/views.py": "@login_required\ndef orders(request):\n    return JsonResponse({})",
}, kes=dict(login=MANUAL))

sc("Rails controller tanpa before_action", {
    "app/controllers/orders_controller.rb": "class OrdersController < ApplicationController\n  def index\n    render json: Order.all\n  end\nend",
}, kes=dict(login=SEMAKLAH))

sc("Go net/http tanpa auth", {
    "main.go": 'package main\nfunc main() {\n\thttp.HandleFunc("/admin", admin)\n\thttp.ListenAndServe(":8080", nil)\n}',
}, kes=dict(login=SEMAKLAH))

sc("Laravel routes tanpa middleware", {
    "routes/api.php": "<?php\nRoute::get('/orders', [OrderController::class, 'index']);",
}, kes=dict(login=SEMAKLAH))

sc("Next.js server action tanpa auth", {
    "app/actions.ts": '"use server";\nexport async function deleteUser(id: string) { await db.user.delete({ where: { id } }) }',
}, kes=dict(login=SEMAKLAH))

sc("SvelteKit +server.ts tanpa auth", {
    "src/routes/admin/+server.ts": "export async function GET() { return new Response(JSON.stringify(await db.all())) }",
}, kes=dict(login=SEMAKLAH))

sc("Cloudflare Worker tanpa auth", {
    "src/worker.ts": "export default {\n  async fetch(request, env) { return Response.json(await env.DB.prepare('select * from users').all()) }\n}",
}, kes=dict(login=SEMAKLAH))

sc("Next.js: middleware auth global", {
    "middleware.ts": "export default clerkMiddleware();\nexport const config = { matcher: ['/api/(.*)'] };",
    "app/api/orders/route.ts": "export async function GET() { return Response.json(await db.order.findMany()) }",
}, kes=dict(login=MANUAL))

sc("Kod klien dan utiliti bukan endpoint", {
    "src/api/client.ts": "export default async function getUsers() { return fetch('/api/users') }",
    "src/functions/sum.ts": "export default function sum(a, b) { return a + b }",
    "src/components/List.tsx": "export default function List() { return items.map(app.get) }",
}, kes=dict(login=BERSIH))

sc("Kunci AI dengan awalan awam (Vite)", {
    "src/App.tsx": "const client = new OpenAI({ apiKey: import.meta.env.VITE_OPENAI_API_KEY, dangerouslyAllowBrowser: true });",
    ".env.example": "VITE_OPENAI_API_KEY=",
}, kes=dict(rahsia=SEMAKLAH), strict=1)

sc("Kunci awam yang sah tak dikira", {
    "src/config.ts": "export const a = import.meta.env.VITE_SUPABASE_ANON_KEY;\nexport const b = process.env.NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY;\n"
                     "export const c = process.env.NEXT_PUBLIC_FIREBASE_API_KEY;\nexport const d = process.env.NEXT_PUBLIC_POSTHOG_KEY;\n"
                     f'export const e = "{fake("pk_" + "live_")}";',
    "src/server.ts": "const s = process.env.STRIPE_SECRET_KEY; const o = process.env.OPENAI_API_KEY;",
}, kes=dict(rahsia=BERSIH), strict=0)

sc(".env tempatan yang di-gitignore (amalan betul)", {
    ".env": f"STRIPE_SECRET_KEY={STRIPE}", ".gitignore": ".env\n", "src/a.ts": "const k = process.env.STRIPE_SECRET_KEY;",
}, kes=dict(rahsia=BERSIH), strict=0, git=True)

sc(".env di-commit", {
    ".env": f"STRIPE_SECRET_KEY={STRIPE}", "src/a.ts": "const k = process.env.STRIPE_SECRET_KEY;",
}, kes=dict(rahsia=SEMAKLAH), strict=1, git=True)

sc("URL database dengan kata laluan", {
    "src/db.ts": 'const url = "postgresql://admin:' + "Xk29fLmQ7pZt" + '@db.prod.internal.io:5432/app";',
}, kes=dict(rahsia=SEMAKLAH), strict=1)

sc("URL database dev tempatan tak dikira", {
    "docker-compose.yml": "environment:\n  DATABASE_URL: postgres://postgres:postgres@localhost:5432/app",
    "README.md": "DATABASE_URL=postgresql://user:password@host:5432/dbname",
}, kes=dict(rahsia=BERSIH), strict=0)

sc("Kunci dalam fail config dan tanpa sambungan", {
    "config/prod.yaml": "aws_key: " + fake("AK" + "IA", 16, "Q"),
    "deploy/id_rsa": "-----BEGIN " + "OPENSSH PRIVATE KEY-----\nabc",
}, kes=dict(rahsia=SEMAKLAH), strict=1)

sc("Sijil awam bukan rahsia", {"certs/ca.pem": "-----BEGIN CERTIFICATE-----\nabc\n-----END CERTIFICATE-----"},
   kes=dict(rahsia=BERSIH), strict=0)

sc("LangChain tanpa had kadar", {
    "api/chat.py": 'from langchain_openai import ChatOpenAI\n@app.post("/chat")\ndef chat(user = Depends(auth)):\n    return ChatOpenAI().invoke("hi")',
}, kes=dict(had=SEMAKLAH))

sc("Vercel AI SDK tanpa had kadar", {
    "app/api/chat/route.ts": 'import { streamText } from "ai";\nimport { openai } from "@ai-sdk/openai";\n'
                             "export async function POST(req) { const s = await auth(); return streamText({ model: openai('gpt-4o') }) }",
}, kes=dict(had=SEMAKLAH))

sc("Komen TODO bukan had kadar", {
    "api/chat.ts": "// TODO: add rate limit later\nexport default async function h(req) { return new Anthropic().messages.create({}) }",
}, kes=dict(had=SEMAKLAH))

sc("AI dengan slowapi", {
    "main.py": 'from slowapi import Limiter\nlimiter = Limiter(key_func=get_remote_address)\n@app.post("/chat")\n@limiter.limit("20/minute")\n'
               "def chat(request, user = Depends(auth)):\n    return OpenAI().chat.completions.create()",
}, kes=dict(had=BERSIH))

sc("Tapak statik tanpa backend", {
    "index.html": "<html><body><form name='waitlist' data-netlify='true'></form></body></html>", "site.css": "body { margin: 0 }",
}, kes=dict(db=BERSIH, storan=BERSIH, login=BERSIH, rahsia=BERSIH, had=BERSIH), strict=0)

# ───────────────────────── Pusingan 2: perangkap salah kesan ─────────────────────────
T = {"src/a.test.ts": "import { test } from 'vitest'"}
sc("CI pasang Playwright tapi tak jalankan test", {
    ".github/workflows/ci.yml": GH_PUSH + "npx playwright install --with-deps && npm run build\n",
    "e2e/a.spec.ts": 'import { test } from "@playwright/test";',
}, semak=dict(ci=SEPARA, e2e=ADA))

sc("Maven -DskipTests", {
    ".github/workflows/ci.yml": GH_PUSH + "mvn -B package -DskipTests\n",
    "src/test/java/AppTest.java": "class AppTest {}",
}, semak=dict(ci=SEPARA, unit=ADA))

sc("Gradle -x test", {
    ".github/workflows/ci.yml": GH_PUSH + "./gradlew build -x test\n",
    "app/src/test/java/AppTest.kt": "class AppTest",
}, semak=dict(ci=SEPARA, unit=ADA))

sc("Prettier menyemak folder test", {".github/workflows/ci.yml": GH_PUSH + "npx prettier --check test/ src/\n", **T},
   semak=dict(ci=SEPARA, unit=ADA))

sc("pnpm install pakej bernama test-utils", {
    ".github/workflows/ci.yml": GH_PUSH + "pnpm install --filter ./packages/test-utils && pnpm build\n", **T,
}, semak=dict(ci=SEPARA, unit=ADA))

sc("npm install jest sahaja", {".github/workflows/ci.yml": GH_PUSH + "npm install --save-dev jest && npm run build\n", **T},
   semak=dict(ci=SEPARA, unit=ADA))

sc("Haskell: stack test", {
    ".github/workflows/ci.yml": GH_PUSH + "stack test\n", "src/Lib.hs": "module Lib where", "test/Spec.hs": "main = hspec spec",
}, semak=dict(ci=ADA, unit=ADA))

sc("Fail bernama Spec/Tests yang bukan test", {
    "src/openapiSpec.ts": "export const spec = {}", "src/abTests.ts": "export const variants = []",
    "src/latestNews.ts": "export {}", "src/protest.py": "x = 1",
}, semak=dict(unit=TIADA))

sc("Klien axios bukan endpoint", {
    "src/services/users.ts": 'export const getUsers = () => api.get("/users");\nexport async function login(b) { return await api.post("/login", b); }',
    "lib/http.js": 'const r = await client.get("/health");\nmodule.exports = { r };',
}, kes=dict(login=BERSIH))

sc("express-session dan authRouter bukan auth global", {
    "app.js": 'app.use(session({ resave: false }));\napp.use("/auth", authRouter);\napp.use(passport.initialize());\napp.use("/admin", adminRouter);',
    "routes/admin.js": 'router.get("/users", (req, res) => res.json(rows));',
}, kes=dict(login=SEMAKLAH))

sc("Skema SQLite di belakang server sendiri", {
    "db/schema.sql": "CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT);",
    "server.js": 'app.get("/me", requireAuth, (req, res) => res.json(db.get(req.user.id)));',
    "package.json": '{"dependencies":{"better-sqlite3":"9","express":"4"}}',
}, kes=dict(db=MANUAL), strict=0)

sc("Django admin.py bukan endpoint", {
    "shop/admin.py": "from django.contrib import admin\nclass OrderAdmin(admin.ModelAdmin):\n    def save_model(self, request, obj, form, change):\n        obj.save()",
    "shop/forms.py": "from django import forms\nclass F(forms.Form):\n    def clean(self): return self.cleaned_data",
}, kes=dict(login=BERSIH))

sc("Jadual dicipta kemudian di-drop", {
    "supabase/migrations/1.sql": "create table tmp (id int);\ncreate table notes (id int);\nalter table notes enable row level security;\n"
                                 "create policy own on notes using (auth.uid() = id);",
    "supabase/migrations/2.sql": "drop table tmp;",
}, kes=dict(db=BERSIH), strict=0)

sc("URL Redis awan dengan kata laluan", {
    "src/cache.ts": 'const url = "rediss://default:' + "Zx81kQp02LmN" + '@eu1-fit-ox-1.upstash.io:6379";',
}, kes=dict(rahsia=SEMAKLAH), strict=1)

sc("URL Mongo dengan pemboleh ubah", {
    "src/db.ts": "const url = `mongodb+srv://app:${process.env.MONGO_PASS}@cluster0.abcde.mongodb.net/app`;",
}, kes=dict(rahsia=BERSIH), strict=0)

sc("Folder di-gitignore berisi kunci", {
    ".gitignore": "secrets/\n", "secrets/server.pem": "-----BEGIN " + "PRIVATE KEY-----\nabc", "src/a.ts": "export {}",
}, kes=dict(rahsia=BERSIH), strict=0, git=True)

sc("Firebase rules dengan fungsi dan if false", {
    "firestore.rules": "match /users/{id} {\n  allow read: if isOwner(id);\n  allow write: if false;\n  allow create: if request.auth != null;\n}",
}, kes=dict(db=BERSIH), strict=0)

sc("Webhook Stripe dengan semakan tandatangan", {
    "api/webhook.ts": "export default async function handler(req, res) {\n"
                      "  const event = stripe.webhooks.constructEvent(req.body, req.headers['stripe-signature'], process.env.STRIPE_WEBHOOK_SECRET);\n}",
}, kes=dict(login=MANUAL, rahsia=BERSIH))

sc("Edge function guna service role tanpa semak pengguna", {
    "supabase/functions/list-users/index.ts": "Deno.serve(async (req) => {\n  const admin = createClient(Deno.env.get('SUPABASE_URL'), Deno.env.get('SUPABASE_SERVICE_ROLE_KEY'));\n"
                                              "  return Response.json(await admin.from('users').select());\n});",
}, kes=dict(login=SEMAKLAH))

sc("Komponen React bukan endpoint walau dalam folder api", {
    "src/pages/api-docs/Page.tsx": "export default function Page() { return <div>router.get('/x')</div> }",
    "src/App.tsx": 'export default function App() { useEffect(() => { router.get("/dashboard") }, []); return null }',
}, kes=dict(login=BERSIH))

# ───────────────────────── Pusingan 3: dari pakej open-source sebenar ─────────────────────────
sc("Nama test mengandungi integer/loader/workload", {
    "tests/test_integers.py": "def test_a(): pass", "tests/test_module_loading.py": "def test_a(): pass",
    "tests/test_workload_identity.py": "def test_a(): pass", "tests/test_download.py": "def test_a(): pass",
}, semak=dict(unit=ADA, integ=TIADA, perf=TIADA))

sc("Folder examples dan docs bukan test projek", {
    "examples/browser/read_only.py": "from playwright.sync_api import sync_playwright",
    "docs_src/perf/demo.py": "x = 1", "lib/a.py": "x = 1",
}, semak=dict(e2e=TIADA, perf=TIADA))

sc("Endpoint contoh dalam docs tak dikira", {
    "docs_src/tutorial/main.py": '@app.get("/items")\ndef items():\n    return []',
    "examples/server.js": 'app.get("/x", (req, res) => res.send("ok"));',
}, kes=dict(login=BERSIH))

sc("Kod pustaka yang cuma mengisytiharkan dangerouslyAllowBrowser", {
    "src/client.ts": "export interface Opts { dangerouslyAllowBrowser?: boolean }\n"
                     "if (!options.dangerouslyAllowBrowser) throw new Error('OpenAI');\nconst u = 'https://api.openai.com/v1';",
}, kes=dict(rahsia=BERSIH), strict=0)

sc("Mesej ralat yang menyebut dangerouslyAllowBrowser: true", {
    "src/client.js": 'throw new Error("Unsafe. Use new OpenAI({ apiKey, dangerouslyAllowBrowser: true }) only if you accept the risk.");',
}, kes=dict(rahsia=BERSIH), strict=0)

sc("Tetapan dangerouslyAllowBrowser sebenar tetap dikesan", {
    "src/ai.ts": 'const c = new OpenAI({ apiKey: userKey, dangerouslyAllowBrowser: true });',
}, kes=dict(rahsia=SEMAKLAH), strict=1)

sc("Kunci ujian dalam folder t/", {"t/unit/security/keys.py": "K = '-----BEGIN " + "PRIVATE KEY-----'"},
   kes=dict(rahsia=SEMAKLAH), strict=0)


def statuses(report, keys):
    rows = [line.split("|") for line in report.splitlines() if line.startswith("| ") and not line.startswith("| Lapisan") and not line.startswith("| Lubang")]
    return {k: (row[2].strip(), row[3].strip()) for k, row in zip(keys, rows)}


def build(root, s):
    for rel, text in s["files"].items():
        full = os.path.join(root, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(text)
    if s["git"]:
        g = ["git", "-C", root, "-c", "user.name=sim", "-c", "user.email=sim@sim.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run(g + ["init", "-q"], check=True, capture_output=True)
        subprocess.run(g + ["add", "-A"], check=True, capture_output=True)
        subprocess.run(g + ["commit", "-qm", "sim", "--allow-empty"], check=True, capture_output=True)


def run(s):
    """Pulangkan senarai (pengimbas, baris, dijangka, dapat, bukti) untuk setiap ketidakpadanan."""
    bad = []
    with tempfile.TemporaryDirectory() as root:
        build(root, s)
        if s["semak"]:
            got = statuses(semak.report(semak.scan(root)), SEMAK_ROWS)
            bad += [("semak", k, want, *got[k]) for k, want in s["semak"].items() if got[k][0] != want]
        if s["kes"] or s["strict"] is not None:
            r = kes.scan(root)
            got = statuses(kes.report(r), KES_ROWS)
            bad += [("keselamatan", k, want, *got[k]) for k, want in s["kes"].items() if got[k][0] != want]
            if s["strict"] is not None and bool(kes.certain(r)) != bool(s["strict"]):
                bad.append(("keselamatan", "--strict", f"exit {s['strict']}", f"exit {int(bool(kes.certain(r)))}", "; ".join(kes.certain(r))[:160]))
    return bad


def main():
    lines, failed, checks = ["# Laporan simulator", ""], 0, 0
    for s in SCENARIOS:
        checks += len(s["semak"]) + len(s["kes"]) + (s["strict"] is not None)
        try:
            bad = run(s)
        except Exception as exc:  # pengimbas tak boleh ranap pada mana-mana repo
            bad = [("ranap", type(exc).__name__, "tiada ralat", str(exc)[:120], "")]
        if bad:
            failed += 1
            lines.append(f"## GAGAL: {s['name']}")
            lines += [f"- `{tool}` {row}: dijangka **{want}**, dapat **{got}** ({ev[:160]})" for tool, row, want, got, ev in bad]
            lines.append("")
        elif "--verbose" in sys.argv:
            lines.append(f"- lulus: {s['name']}")
    summary = f"{len(SCENARIOS) - failed}/{len(SCENARIOS)} senario lulus ({checks} semakan), {failed} gagal."
    lines.insert(2, summary + "\n")
    out = os.path.join(HERE, "..", "sim-report")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines[3:]) if failed else "")
    print(summary)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
