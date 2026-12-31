#!/usr/bin/env python3
"""Imbas repo untuk tanda-tanda lima lubang keselamatan app vibe-coded. Baca fail sahaja.

Guna:  python3 keselamatan.py [path] [--json] [--sejarah] [--strict]
  --sejarah  imbas juga sejarah git untuk kunci yang pernah di-commit
  --strict   keluar dengan kod 1 kalau ada dapatan pasti (untuk CI)

Nilai rahsia TIDAK dicetak, hanya fail:baris. Tiada dapatan TIDAK bermaksud selamat.
"""
import base64
import json
import os
import re
import subprocess
import sys

SKIP_DIRS = {".git", "node_modules", "dist", "build", "out", "vendor", ".venv", "venv",
             "__pycache__", ".next", ".nuxt", "target", "coverage", ".cache", "sim-report"}
SKIP_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "Cargo.lock",
              "poetry.lock", "composer.lock", "Gemfile.lock", "go.sum"}
CODE_EXT = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".go", ".rb", ".php", ".vue", ".svelte"}
FRONT_EXT = {".tsx", ".jsx", ".vue", ".svelte", ".html"}
MAX_BYTES = 1_000_000
CAP = 6
HERE = os.path.dirname(os.path.realpath(__file__))
SELF_PATH = "scripts/" + os.path.basename(__file__)  # corak dalam skrip ini sendiri bukan rahsia

# --- 4. Kunci rahsia. Kunci yang memang awam (pk_, anon key, PayPal client id) tak dikira.
SECRETS = [(label, re.compile(pat)) for label, pat in [
    ("Stripe secret key", r"\b[sr]k_live_[A-Za-z0-9]{16,}"),
    ("Stripe secret key (test)", r"\b[sr]k_test_[A-Za-z0-9]{16,}"),
    ("Stripe webhook secret", r"\bwhsec_[A-Za-z0-9]{24,}"),
    ("Anthropic key", r"\bsk-ant-[A-Za-z0-9_\-]{32,}"),
    ("OpenAI key", r"\bsk-(?:proj|svcacct|admin)-[A-Za-z0-9_\-]{32,}|\bsk-[A-Za-z0-9]{40,}"),
    ("Google API key (kunci web Firebase memang awam; yang lain tidak)", r"\bAIza[0-9A-Za-z_\-]{35}(?![0-9A-Za-z_\-])"),
    ("AWS access key", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("GitHub token", r"\bgh[pousr]_[A-Za-z0-9]{36,}|\bgithub_pat_[A-Za-z0-9_]{40,}"),
    ("Slack token", r"\bxox[baprs]-[A-Za-z0-9\-]{10,}"),
    ("SendGrid key", r"\bSG\.[A-Za-z0-9_\-]{22}\.[A-Za-z0-9_\-]{43}"),
    ("Telegram bot token", r"\b\d{8,10}:AA[A-Za-z0-9_\-]{33}(?![A-Za-z0-9_\-])"),
    ("Private key", r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY"),
]]
JWT = re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.(eyJ[A-Za-z0-9_\-]{8,})\.[A-Za-z0-9_\-]{8,}")
EXPOSED_ENV = re.compile(
    r"\b(?:VITE|NEXT_PUBLIC|REACT_APP|PUBLIC|EXPO_PUBLIC|NUXT_PUBLIC|GATSBY)_[A-Z0-9_]*"
    r"(?:SECRET|SERVICE_ROLE|PRIVATE_KEY|PASSWORD)[A-Z0-9_]*")
GENERIC = re.compile(
    r"""(?i)\b(?:api[_-]?key|secret|passwd|password|auth[_-]?token|access[_-]?token|private[_-]?key)\w*["']?"""
    r"""\s*[:=]\s*["']([^"'\s]{20,})["']""")
PLACEHOLDER = re.compile(r"(?i)(your|example|sample|dummy|placeholder|changeme|xxxx|0000|test|fake|mock|<|\$\{|\{\{|process\.env|import\.meta|os\.environ)")
ENV_EXAMPLE = re.compile(r"(?i)(example|sample|template|dist|defaults?)")

# --- 1. Database
CREATE_TABLE = re.compile(r"create\s+table\s+(?:if\s+not\s+exists\s+)?([\w\".]+)", re.I)
ENABLE_RLS = re.compile(r"alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?([\w\".]+)\s+enable\s+row\s+level\s+security", re.I)
SQL_OPEN = re.compile(r"(?:using|with\s+check)\s*\(\s*true\s*\)", re.I)
RULES_OPEN = re.compile(r"allow\s+[\w, ]+:\s*if\s+true\b", re.I)
RTDB_OPEN = re.compile(r"""["']\.(?:read|write)["']\s*:\s*(?:true|["']true["'])""")
USES_HOSTED_DB = re.compile(r"@supabase/supabase-js|supabase-py|\bfirebase\b|firebase-admin|\bconvex\b|pocketbase", re.I)

# --- 2. Storan
PUBLIC_BUCKET = re.compile(
    r"""create_?[Bb]ucket\([^)]*["']?public["']?\s*[:=]\s*[Tt]rue|["']public-read(?:-write)?["']|"""
    r"""blockPublicAccess\s*:\s*false|BlockPublicAcls["']?\s*[:=]\s*[Ff]alse""", re.S)
SQL_BUCKET = re.compile(r"(?:insert\s+into|update)\s+storage\.buckets\b[^;]*\btrue\b", re.I | re.S)

# --- 3. Login
ROUTE_DIR = re.compile(r"(^|/)(pages/api|app/api|server/api|netlify/functions|supabase/functions|edge-functions)/|^(api|functions)/")
HANDLER_IN_ROUTE_DIR = re.compile(
    r"export\s+default\b|exports\.handler|export\s+const\s+handler|Deno\.serve|"
    r"export\s+(?:async\s+)?function\s+(?:GET|POST|PUT|PATCH|DELETE)\b|export\s+const\s+(?:GET|POST|PUT|PATCH|DELETE)\b")
HANDLER_ANYWHERE = re.compile(
    r"\b(?:app|router|server|api)\.(?:get|post|put|patch|delete|all)\(\s*[\"'`]/|"
    r"@(?:app|router|api|bp)\.(?:route|get|post|put|patch|delete)\(")
AUTH = re.compile(
    r"(?i)(auth|session|getUser|currentUser|jwt|bearer|verify|login_required|permission|requireUser|"
    r"clerk|passport|cookie|signature|api[_-]?key|Depends\()")
TEST_DIRS = {"test", "tests", "__tests__", "spec", "fixtures", "testdata", "mocks", "__mocks__", "examples"}
TEST_FILE = re.compile(r"(\.(test|spec)\.[a-z]+$|^test_.+\.py$|_test\.(py|go|rb)$)")

# --- 5. Had kadar
AI_CALL = re.compile(
    r"api\.openai\.com|api\.anthropic\.com|generativelanguage\.googleapis\.com|api\.elevenlabs\.io|api\.replicate\.com|"
    r"new\s+(?:OpenAI|Anthropic|GoogleGenerativeAI|GoogleGenAI)\(|\b(?:OpenAI|Anthropic|AsyncOpenAI|AsyncAnthropic)\(|"
    r"chat\.completions\.create|\bmessages\.create\(|generateContent\(|"
    r"""from\s+["'](?:openai|@anthropic-ai/sdk|@google/generative-ai|@google/genai|ai)["']""")
AI_HOST = re.compile(r"api\.openai\.com|api\.anthropic\.com|generativelanguage\.googleapis\.com|api\.elevenlabs\.io|api\.replicate\.com")
RATE_LIMIT = re.compile(r"(?i)(rate[_\-. ]?limit|express-rate-limit|@upstash/ratelimit|slowapi|flask[_-]limiter|"
                        r"rack[:_-]attack|limiter\.(?:limit|check)|too many requests|\b429\b)")


def table(name):
    return name.replace('"', "").lower()


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def strip_sql_comments(text):
    """Buang komen SQL tetapi kekalkan bilangan baris."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"--[^\n]*", "", text)


def service_role_jwt(payload_b64):
    try:
        raw = base64.urlsafe_b64decode(payload_b64 + "=" * (-len(payload_b64) % 4))
        return json.loads(raw).get("role") == "service_role"
    except Exception:
        return False


def find_secrets(text):
    """Pulangkan [(kedudukan, label, pasti)] tanpa nilai rahsia."""
    hits = []
    for label, pat in SECRETS:
        hits += [(m.start(), label, True) for m in pat.finditer(text)]
    hits += [(m.start(), "Supabase service_role key", True) for m in JWT.finditer(text) if service_role_jwt(m.group(1))]
    hits += [(m.start(), f"rahsia dengan awalan awam {m.group(0)}", True) for m in EXPOSED_ENV.finditer(text)]
    sure_lines = {line_of(text, pos) for pos, _, _ in hits}
    for m in GENERIC.finditer(text):
        value = m.group(1)
        if PLACEHOLDER.search(value) or not (re.search(r"\d", value) and re.search(r"[A-Za-z]", value)):
            continue
        if line_of(text, m.start()) not in sure_lines:
            hits.append((m.start(), "mungkin rahsia: nilai tetap dalam kod", False))
    return hits


def read_text(full):
    try:
        if os.path.getsize(full) > MAX_BYTES:
            return None
        with open(full, "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    if b"\0" in data[:8192]:
        return None
    return data.decode("utf-8", errors="ignore")


def git(root, *args, timeout=60):
    try:
        p = subprocess.run(["git", "-C", root, *args], capture_output=True, timeout=timeout)
        return p.stdout.decode("utf-8", errors="ignore") if p.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def scan_history(root):
    """Kunci (corak pasti sahaja) yang pernah ditambah dalam mana-mana commit."""
    log = git(root, "log", "--all", "-p", "--no-color", "--unified=0", "--format=commit %h", timeout=120)
    if log is None:
        return None
    found, commit, path = [], "?", "?"
    for line in log.splitlines():
        if line.startswith("commit "):
            commit = line[7:]
        elif line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("+") and os.path.basename(path) not in SKIP_FILES and not path.endswith(SELF_PATH):
            for _, label, sure in find_secrets(line):
                item = f"commit {commit} {path} ({label})"
                if sure and item not in found:
                    found.append(item)
    return found


def scan(root, history=False):
    out = {"rahsia": [], "mungkin_rahsia": [], "env_dijejak": [], "sejarah": [], "sejarah_diimbas": False,
           "tanpa_rls": [], "polisi_terbuka": [], "storan_awam": [], "endpoint_tanpa_auth": [],
           "endpoint": 0, "ai_tanpa_had": [], "ai_di_front_end": [], "ada_sql": False, "db_hos": False}
    tables, secured, ai_files, has_limit = {}, set(), [], False
    for base, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            full = os.path.join(base, name)
            if name in SKIP_FILES or os.path.dirname(os.path.realpath(full)) == HERE:
                continue
            text = read_text(full)
            if not text:
                continue
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            ext = os.path.splitext(name)[1].lower()
            in_test = bool(TEST_DIRS & {p.lower() for p in rel.split("/")[:-1]}) or bool(TEST_FILE.search(name))
            for pos, label, sure in find_secrets(text):
                item = f"{rel}:{line_of(text, pos)} ({label})"
                if sure and in_test:  # biasanya data ujian, tapi tetap perlu dilihat
                    sure, item = False, item[:-1] + "; dalam fail test, mungkin data ujian)"
                bucket = out["rahsia"] if sure else out["mungkin_rahsia"]
                if item not in bucket:
                    bucket.append(item)
            if in_test:
                continue  # fixture ujian bukan konfigurasi production
            if name in ("package.json", "requirements.txt", "pyproject.toml", "firebase.json") and USES_HOSTED_DB.search(text):
                out["db_hos"] = True
            if ext == ".sql":
                out["ada_sql"] = True
                sql = strip_sql_comments(text)
                for m in CREATE_TABLE.finditer(sql):
                    t = table(m.group(1))
                    if "." in t and not t.startswith("public."):
                        continue  # skema sistem (auth, storage, ...) bukan tanggungjawab app
                    tables.setdefault(t.removeprefix("public."), f"{rel}:{line_of(sql, m.start())}")
                secured.update(table(m.group(1)).removeprefix("public.") for m in ENABLE_RLS.finditer(sql))
                out["polisi_terbuka"] += [f"{rel}:{line_of(sql, m.start())} (using true)" for m in SQL_OPEN.finditer(sql)]
                out["storan_awam"] += [f"{rel}:{line_of(sql, m.start())}" for m in SQL_BUCKET.finditer(sql)]
            if ext == ".rules":
                out["polisi_terbuka"] += [f"{rel}:{line_of(text, m.start())} (if true)" for m in RULES_OPEN.finditer(text)]
            if name.endswith(".rules.json"):
                out["polisi_terbuka"] += [f"{rel}:{line_of(text, m.start())} (terbuka)" for m in RTDB_OPEN.finditer(text)]
            if ext in CODE_EXT or ext in (".tf", ".yml", ".yaml", ".json"):
                out["storan_awam"] += [f"{rel}:{line_of(text, m.start())}" for m in PUBLIC_BUCKET.finditer(text)]
            if ext not in CODE_EXT and ext != ".html":
                continue
            if RATE_LIMIT.search(text):
                has_limit = True
            in_route_dir = bool(ROUTE_DIR.search(rel))
            if AI_CALL.search(text):
                ai_files.append(rel)
                if AI_HOST.search(text) and ext in FRONT_EXT and not in_route_dir:
                    out["ai_di_front_end"].append(rel)
            if ext in CODE_EXT and not TEST_FILE.search(name):
                is_endpoint = (in_route_dir and HANDLER_IN_ROUTE_DIR.search(text)) or HANDLER_ANYWHERE.search(text)
                if is_endpoint:
                    out["endpoint"] += 1
                    if not AUTH.search(text):
                        out["endpoint_tanpa_auth"].append(rel)
    out["polisi_terbuka"] = list(dict.fromkeys(out["polisi_terbuka"]))
    out["storan_awam"] = list(dict.fromkeys(out["storan_awam"]))
    out["tanpa_rls"] = [f"{where} (jadual {t})" for t, where in tables.items() if t not in secured]
    out["ai_tanpa_had"] = [] if has_limit else ai_files
    tracked = git(root, "ls-files")
    if tracked:
        out["env_dijejak"] = [p for p in tracked.splitlines()
                              if re.match(r"^\.env(\..+)?$", os.path.basename(p)) and not ENV_EXAMPLE.search(os.path.basename(p))]
    if history:
        hist = scan_history(root)
        out["sejarah_diimbas"] = hist is not None
        out["sejarah"] = hist or []
    return out


def certain(r):
    """Dapatan yang cukup pasti untuk menggagalkan CI."""
    return r["rahsia"] + r["env_dijejak"] + r["sejarah"] + r["tanpa_rls"] + r["storan_awam"] + r["ai_di_front_end"]


def cell(items):
    extra = f", +{len(items) - CAP} lagi" if len(items) > CAP else ""
    return ", ".join(items[:CAP]) + extra


def report(r):
    rows = []

    def row(title, found, empty, empty_status="Tiada tanda"):
        rows.append(f"| {title} | {'Perlu semak' if found else empty_status} | {cell(found) if found else empty} |")

    db = r["tanpa_rls"] + r["polisi_terbuka"]
    if r["ada_sql"] or db:
        row("1. Database terbuka", db, "setiap jadual dalam fail SQL ada RLS; sahkan polisinya")
    elif r["db_hos"]:
        row("1. Database terbuka", [], "guna database hos tapi tiada SQL/rules dalam repo: semak RLS di dashboard", "Semak manual")
    else:
        row("1. Database terbuka", [], "tiada database dikesan dalam repo")
    row("2. Storan fail awam", r["storan_awam"], "tiada bucket awam dalam kod; tetapan dashboard tak dapat dilihat")
    if r["endpoint_tanpa_auth"]:
        row("3. Login boleh dilangkau", [f"{p} (tiada semakan auth kelihatan)" for p in r["endpoint_tanpa_auth"]], "")
    elif r["endpoint"]:
        row("3. Login boleh dilangkau", [], f"{r['endpoint']} endpoint ada kata kunci auth: sahkan ia benar-benar menyemak sesi dan pemilikan", "Semak manual")
    else:
        row("3. Login boleh dilangkau", [], "tiada endpoint server dikesan")
    secrets = (r["rahsia"] + [f"{p} (fail .env dijejak git)" for p in r["env_dijejak"]] + r["sejarah"]
               + [f"{p} (panggilan AI terus dari front end)" for p in r["ai_di_front_end"]] + r["mungkin_rahsia"])
    hist = "sejarah git bersih" if r["sejarah_diimbas"] else "sejarah git tak diimbas (guna --sejarah)"
    row("4. Kunci rahsia terdedah", secrets, f"tiada corak kunci dikenali; {hist}")
    row("5. Tiada had kadar (AI)", r["ai_tanpa_had"], "tiada panggilan AI tanpa had kadar dikesan")
    return "\n".join(["| Lubang | Status | Bukti |", "|---|---|---|"] + rows + [
        "", "Heuristik: \"Tiada tanda\" bukan bukti selamat. Buka setiap bukti dan sahkan."])


def main():
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    unknown = flags - {"--json", "--sejarah", "--strict"}
    if unknown:
        sys.exit(f"Flag tak dikenali: {', '.join(sorted(unknown))}. Guna --json, --sejarah, --strict.")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = os.path.abspath(args[0] if args else ".")
    if not os.path.isdir(root):
        print(f"Bukan folder: {root}", file=sys.stderr)
        sys.exit(2)
    r = scan(root, history="--sejarah" in flags)
    print(json.dumps(r, indent=2, ensure_ascii=False) if "--json" in flags else report(r))
    if "--strict" in flags and certain(r):
        sys.exit(1)


if __name__ == "__main__":
    main()
