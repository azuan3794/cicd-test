#!/usr/bin/env python3
"""Imbas repo untuk tanda-tanda lima lubang keselamatan app vibe-coded. Baca fail sahaja.

Guna:  python3 keselamatan.py [path] [--json]
Nilai rahsia TIDAK dicetak, hanya fail:baris. Tiada dapatan TIDAK bermaksud selamat.
"""
import json
import os
import re
import sys

SKIP_DIRS = {".git", "node_modules", "dist", "build", "out", "vendor", ".venv", "venv",
             "__pycache__", ".next", ".nuxt", "target", "coverage", ".cache", "sim-report"}
EXT = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".go", ".rb", ".php", ".html",
       ".vue", ".svelte", ".sql", ".json", ".yml", ".yaml", ".toml", ".env", ".rules", ".sh"}
SKIP_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml"}
MAX_BYTES = 400_000
HERE = os.path.dirname(os.path.realpath(__file__))

# Kunci yang tak sepatutnya ada dalam repo. Kunci awam (pk_, anon key, PayPal client id) tak dikira.
SECRETS = [
    ("Stripe secret key", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{10,}")),
    ("OpenAI/Anthropic key", re.compile(r"\bsk-(proj-|ant-)?[A-Za-z0-9_\-]{24,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\b(ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40,})")),
    ("Private key", re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]
PUBLIC_PREFIX_SECRET = re.compile(
    r"\b(VITE|NEXT_PUBLIC|REACT_APP|PUBLIC|EXPO_PUBLIC)_[A-Z0-9_]*(SECRET|SERVICE_ROLE|PRIVATE_KEY)")
CREATE_TABLE = re.compile(r"create\s+table\s+(?:if\s+not\s+exists\s+)?([\w\".]+)", re.I)
ENABLE_RLS = re.compile(r"alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?([\w\".]+)\s+enable\s+row\s+level\s+security", re.I)
OPEN_POLICY = re.compile(r"(using|with\s+check)\s*\(\s*true\s*\)|allow\s+[\w, ]*write[\w, ]*:\s*if\s+true", re.I)
PUBLIC_BUCKET = re.compile(
    r"createBucket\([^)]*public\s*:\s*true|storage\.buckets[^;]*\btrue\b|['\"]public-read(-write)?['\"]", re.I | re.S)
AI_CALL = re.compile(r"(api\.openai\.com|api\.anthropic\.com|generativelanguage\.googleapis\.com|"
                     r"new OpenAI\(|new Anthropic\(|chat\.completions\.create|messages\.create\()")
RATE_LIMIT = re.compile(r"(rate.?limit|ratelimit|throttle|express-rate-limit|@upstash/ratelimit|slowapi)", re.I)


def table(name):
    return name.replace('"', "").lower().removeprefix("public.")


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def scan(root):
    out = {"rahsia": [], "tanpa_rls": [], "polisi_terbuka": [], "storan_awam": [], "ai_tanpa_had": [], "ada_sql": False}
    tables, secured, ai_files, has_limit = {}, set(), [], False
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            full = os.path.join(base, name)
            ext = os.path.splitext(name)[1].lower()
            is_env = name == ".env" or name.startswith(".env.")
            if not (ext in EXT or is_env) or name in SKIP_FILES or os.path.dirname(os.path.realpath(full)) == HERE:
                continue
            try:
                if os.path.getsize(full) > MAX_BYTES:
                    continue
                with open(full, encoding="utf-8", errors="ignore") as fh:
                    text = fh.read()
            except OSError:
                continue
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            for label, pat in SECRETS:
                for m in pat.finditer(text):
                    out["rahsia"].append(f"{rel}:{line_of(text, m.start())} ({label})")
            for m in PUBLIC_PREFIX_SECRET.finditer(text):
                out["rahsia"].append(f"{rel}:{line_of(text, m.start())} (rahsia dengan awalan awam {m.group(0)})")
            if ext == ".sql":
                out["ada_sql"] = True
                for m in CREATE_TABLE.finditer(text):
                    tables.setdefault(table(m.group(1)), f"{rel}:{line_of(text, m.start())}")
                secured.update(table(m.group(1)) for m in ENABLE_RLS.finditer(text))
            if ext in (".sql", ".rules"):
                out["polisi_terbuka"] += [f"{rel}:{line_of(text, m.start())}" for m in OPEN_POLICY.finditer(text)]
            out["storan_awam"] += [f"{rel}:{line_of(text, m.start())}" for m in PUBLIC_BUCKET.finditer(text)]
            if AI_CALL.search(text):
                ai_files.append(rel)
            if RATE_LIMIT.search(text):
                has_limit = True
    out["tanpa_rls"] = [f"{where} (jadual {t})" for t, where in tables.items() if t not in secured]
    out["ai_tanpa_had"] = [] if has_limit else ai_files
    return out


def report(r):
    def row(title, found, empty):
        return f"| {title} | {'Perlu semak' if found else 'Tiada tanda'} | {', '.join(found[:8]) if found else empty} |"
    return "\n".join([
        "| Lubang | Status | Bukti |", "|---|---|---|",
        row("1. Database terbuka", r["tanpa_rls"] + r["polisi_terbuka"],
            "semua jadual dalam SQL ada RLS" if r["ada_sql"] else "tiada fail SQL: semak di dashboard database"),
        row("2. Storan fail awam", r["storan_awam"], "semak juga tetapan bucket di dashboard"),
        "| 3. Login boleh dilangkau | Semak manual | pengimbas tak boleh sahkan ini |",
        row("4. Kunci rahsia terdedah", r["rahsia"], "corak biasa sahaja; sejarah git tak diimbas"),
        row("5. Tiada had kadar (AI)", r["ai_tanpa_had"], "tiada panggilan AI tanpa had dikesan"),
    ])


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = os.path.abspath(args[0] if args else ".")
    if not os.path.isdir(root):
        sys.exit(f"Bukan folder: {root}")
    r = scan(root)
    print(json.dumps(r, indent=2, ensure_ascii=False) if "--json" in sys.argv else report(r))


if __name__ == "__main__":
    main()
