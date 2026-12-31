#!/usr/bin/env python3
"""Imbas sebuah repo untuk CI/CD dan lima lapisan test. Baca fail sahaja.

Guna:  python3 semak.py [path] [--json]
Dapatan ialah heuristik (nama fail + kata kunci): sahkan dengan membuka bukti.
"""
import json
import os
import re
import sys

SKIP_DIRS = {".git", "node_modules", "dist", "build", "out", "vendor", ".venv", "venv",
             "__pycache__", ".next", ".nuxt", "target", "coverage", ".cache", "sim-report"}
CODE_EXT = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".go", ".rs", ".rb", ".php",
            ".java", ".kt", ".cs", ".swift", ".sh", ".dart", ".vue", ".svelte"}
MANIFESTS = {"package.json", "pyproject.toml", "requirements.txt", "requirements-dev.txt",
             "Pipfile", "go.mod", "Cargo.toml", "Gemfile", "composer.json", "pom.xml",
             "build.gradle", "build.gradle.kts", "Makefile", "tox.ini", "pubspec.yaml"}
MAX_BYTES = 400_000

CI_FILES = [
    (re.compile(r"^\.github/workflows/[^/]+\.ya?ml$"), "GitHub Actions"),
    (re.compile(r"^\.gitlab-ci\.yml$"), "GitLab CI"),
    (re.compile(r"^\.circleci/config\.yml$"), "CircleCI"),
    (re.compile(r"^azure-pipelines\.ya?ml$"), "Azure Pipelines"),
    (re.compile(r"^bitbucket-pipelines\.yml$"), "Bitbucket Pipelines"),
    (re.compile(r"^Jenkinsfile$"), "Jenkins"),
    (re.compile(r"^\.travis\.yml$"), "Travis CI"),
    (re.compile(r"^\.drone\.yml$"), "Drone"),
    (re.compile(r"^\.buildkite/.+\.ya?ml$"), "Buildkite"),
]
DEPLOY_FILES = {"netlify.toml": "Netlify", "vercel.json": "Vercel", "render.yaml": "Render",
                "fly.toml": "Fly.io", "Procfile": "Heroku", "firebase.json": "Firebase",
                "wrangler.toml": "Cloudflare"}
CI_RUNS_TESTS = re.compile(
    r"\b(npm (run )?test|npm run (e2e|simulate|check)|yarn test|pnpm (run )?test|bun test|"
    r"pytest|vitest|jest|mocha|playwright|cypress|go test|cargo test|phpunit|rspec|"
    r"gradlew? test|mvn (test|verify)|dotnet test|flutter test|tox|make (test|check)|"
    r"simulate\.(m?js|ts|py))", re.I)

UNIT_NAME = re.compile(r"(\.(test|spec)\.[a-z]+$|^test_.+\.py$|_test\.(py|go|rb|dart)$|Tests?\.(java|kt|cs)$)")
UNIT_DIR = re.compile(r"(^|/)(tests?|__tests__|spec)(/|$)")
UNIT_DEPS = re.compile(r"\b(vitest|jest|mocha|ava|jasmine|pytest|unittest|phpunit|rspec|junit|xunit|nunit)\b", re.I)
INTEG = re.compile(r"(^|[/_.\-])(integration|integ|contract)([/_.\-]|$)", re.I)
INTEG_DEPS = re.compile(r"\b(supertest|testcontainers|msw|pact|httpx\.AsyncClient|TestClient|WebApplicationFactory)\b")
E2E_PATH = re.compile(r"(^|[/_.\-])(e2e|end-to-end|cypress|playwright|simulate|smoke)([/_.\-]|$)", re.I)
E2E_CODE = re.compile(r"""(@playwright/test|["']playwright["']|from playwright|["']cypress["']|cy\.visit\(|"""
                      r"""["']puppeteer["']|selenium|webdriver|testcafe|["']detox["']|maestro)""", re.I)
PERF_PATH = re.compile(r"(^|[/_.\-])(perf|performance|bench|benchmarks?|load-?test|lighthouserc|k6)([/_.\-]|$)", re.I)
PERF_CODE = re.compile(r"(lighthouse|@lhci|\bk6\b|artillery|autocannon|locust|pytest-benchmark|"
                       r"size-limit|bundlesize|web-vitals|testing\.B\b|criterion)", re.I)


def walk(root):
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            full = os.path.join(base, f)
            yield os.path.relpath(full, root).replace(os.sep, "/"), full


def read(full):
    try:
        if os.path.getsize(full) > MAX_BYTES:
            return ""
        with open(full, "r", encoding="utf-8", errors="ignore") as fh:
            return fh.read()
    except OSError:
        return ""


def add(bucket, item, cap=8):
    if item not in bucket and len(bucket) < cap:
        bucket.append(item)


def scan(root):
    ci, ci_tests, deploy = [], [], []
    ev = {"unit": [], "integration": [], "e2e": [], "perf": []}
    code_files = 0
    for rel, full in walk(root):
        name = os.path.basename(rel)
        ext = os.path.splitext(name)[1].lower()
        is_ci = False
        for pat, label in CI_FILES:
            if pat.match(rel):
                is_ci = True
                add(ci, f"{rel} ({label})")
                if CI_RUNS_TESTS.search(read(full)):
                    add(ci_tests, rel)
        if rel in DEPLOY_FILES:
            add(deploy, f"{rel} ({DEPLOY_FILES[rel]})")
        if is_ci:
            continue
        is_code = ext in CODE_EXT
        is_manifest = name in MANIFESTS
        if is_code:
            code_files += 1
        if not (is_code or is_manifest):
            continue
        text = read(full)
        in_integ = bool(INTEG.search(rel))
        in_e2e = bool(E2E_PATH.search(rel))
        in_perf = bool(PERF_PATH.search(rel))
        if is_code:
            if in_integ:
                add(ev["integration"], rel)
            if in_e2e or E2E_CODE.search(text):
                add(ev["e2e"], rel)
            if in_perf:
                add(ev["perf"], rel)
            if (UNIT_NAME.search(name) or UNIT_DIR.search(rel)) and not (in_integ or in_e2e or in_perf):
                add(ev["unit"], rel)
            if INTEG_DEPS.search(text):
                add(ev["integration"], rel)
        if is_manifest:
            for key, pat in (("unit", UNIT_DEPS), ("integration", INTEG_DEPS), ("e2e", E2E_CODE), ("perf", PERF_CODE)):
                m = pat.search(text)
                if m:
                    add(ev[key], f"{rel} (sebut {m.group(0).strip(chr(34) + chr(39))})")
    return {"ci": ci, "ci_runs_tests": ci_tests, "deploy": deploy, "code_files": code_files, **ev}


def status(found, partial=False):
    return "Tak ada" if not found else ("Separa" if partial else "Ada")


def report(r):
    rows = []
    if not r["ci"]:
        note = "tiada fail pipeline"
        if r["deploy"]:
            note += "; auto-deploy tanpa test: " + ", ".join(r["deploy"])
        rows.append(("CI/CD pipeline", "Tak ada", note))
    elif not r["ci_runs_tests"]:
        rows.append(("CI/CD pipeline", "Separa", "pipeline wujud tapi tak nampak arahan test: " + ", ".join(r["ci"])))
    else:
        rows.append(("CI/CD pipeline", "Ada", "jalankan test: " + ", ".join(r["ci_runs_tests"])))
    for key, label in (("unit", "Unit test"), ("integration", "Integration test"),
                       ("e2e", "End-to-end test"), ("perf", "Performance test")):
        found = r[key]
        only_manifest = bool(found) and all("(sebut " in x for x in found)
        note = ", ".join(found) if found else "tiada bukti"
        if only_manifest:
            note += " (tool disebut, tiada fail test dijumpai)"
        rows.append((label, status(found, only_manifest), note))
    out = ["| Lapisan | Status | Bukti |", "|---|---|---|"]
    out += [f"| {a} | {b} | {c} |" for a, b, c in rows]
    out.append("")
    out.append(f"Fail kod diimbas: {r['code_files']}. Dapatan ini heuristik: buka bukti untuk sahkan.")
    if r["code_files"] == 0:
        out.append("Tiada fail kod dijumpai: repo ini mungkin tak perlukan test.")
    if r["ci"] and r["deploy"]:
        out.append("Ada config deploy (" + ", ".join(r["deploy"]) + "): semak sama ada deploy menunggu CI lulus.")
    return "\n".join(out)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = os.path.abspath(args[0] if args else ".")
    if not os.path.isdir(root):
        sys.exit(f"Bukan folder: {root}")
    r = scan(root)
    print(json.dumps(r, indent=2, ensure_ascii=False) if "--json" in sys.argv else report(r))


if __name__ == "__main__":
    main()
