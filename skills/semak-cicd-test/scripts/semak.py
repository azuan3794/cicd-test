#!/usr/bin/env python3
"""Imbas sebuah repo untuk CI/CD dan lima lapisan test. Baca fail sahaja.

Guna:  python3 semak.py [path] [--json]
Dapatan ialah heuristik (nama fail + kata kunci): sahkan dengan membuka bukti.
"""
import json
import os
import re
import stat
import sys

SKIP_DIRS = {".git", "node_modules", "dist", "build", "out", "vendor", ".venv", "venv",
             "__pycache__", ".next", ".nuxt", "target", "coverage", ".cache", "sim-report"}
CODE_EXT = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".go", ".rs", ".rb", ".php",
            ".java", ".kt", ".cs", ".swift", ".sh", ".dart", ".vue", ".svelte", ".ex", ".exs",
            ".scala", ".groovy", ".c", ".cc", ".cpp", ".hs", ".clj", ".ml", ".lua", ".jl", ".zig", ".erl", ".bats"}
MANIFESTS = {"package.json", "pyproject.toml", "requirements.txt", "requirements-dev.txt",
             "Pipfile", "go.mod", "Cargo.toml", "Gemfile", "composer.json", "pom.xml",
             "build.gradle", "build.gradle.kts", "Makefile", "tox.ini", "pubspec.yaml"}
MAX_BYTES = 400_000
SELF = os.path.realpath(__file__)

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
# Arahan yang menjalankan test. Dinilai satu arahan pada satu masa (lihat runs_tests).
_END = r"""(?=$|[\s"'\])}])"""
# Antara pengurus pakej dan `test` hanya boleh ada kata penghubung yang dikenali, supaya
# `npm publish --tag test` atau `npm run build --mode test` tak dikira.
_PM_MID = (r"(?:\s+(?:run|run-script|workspaces|workspace\s+\S+|foreach(?:\s+-\S+)*|-r|--recursive|-ws|--workspaces|"
           r"--workspace[= ]\S+|-w\s+\S+|--filter[= ]\S+|-F\s+\S+|--silent|-s|--if-present|--parallel|--stream|--color))*")
PM_TEST = re.compile(r"\b(?:npm|pnpm|yarn|bun)\b" + _PM_MID + r"\s+(?:test|t|e2e|simulate)(?::[\w:-]+)?" + _END)
RUNNER_TEST = re.compile(
    r"\b(?:npx|bunx|dlx|exec)\s+(?:--?\S+\s+)*(?:vitest|jest|mocha|ava|karma|lhci)\b|"
    r"\bplaywright\s+test\b|\bcypress\s+run\b|cypress-io/github-action|"
    r"\b(?:turbo|nx|lerna)\b(?:\s+\S+)*?\s+(?:test|e2e)(?::[\w:-]+)?" + _END)
TOOL_TEST = re.compile(r"""(?:^|[\s/"'\[])(?:pytest|py\.test|vitest|jest|mocha|phpunit|pest|rspec|behave|karma|nox|tox|lhci|ctest)""" + _END)
LANG_TEST = re.compile(
    r"\b(?:go|cargo|dotnet|flutter|dart|deno|mix|swift|sbt|lein|stack|cabal|hatch|bun)\s+(?:run\s+)?(?:test|nextest)\b|"
    r"\bzig\s+build\s+test\b|-m\s+unittest\b|\bmanage\.py\s+test\b|\b(?:rails|rake|artisan)\s+(?:test|spec)\b|"
    r"\bcomposer\s+(?:run(?:-script)?\s+)?test\b|\bmake\s+(?:test|check)\b|\bk6\s+run\b|\bxcodebuild\b.*\btest\b|"
    r"\bsimulate\.(?:m?js|ts|py)\b|\bnode\s+--test\b", re.I)
JVM_TEST = re.compile(r"\bmvnw?\b.*\b(?:test|verify|install|package)\b|\bgradlew?\b.*\b(?:test|check|build)\b")
JVM_SKIP = re.compile(r"-DskipTests|-Dmaven\.test\.skip|-x\s+test\b|--exclude-task\s+test\b")
INSTALLING = re.compile(r"\b(?:install|add|remove|uninstall|pip3?|create|init)\b|\bnpm\s+(?:i|ci)\b")


MAX_LINE = 2000  # arahan sebenar pendek; had ini mengelakkan regex lambat pada baris gergasi


def runs_tests(text):
    """Benar kalau mana-mana arahan dalam fail CI benar-benar menjalankan test (bukan sekadar memasang tool)."""
    for line in text.splitlines():
        line = line[:MAX_LINE]
        if line.lstrip().startswith(("#", "//")):
            continue  # komen
        line = re.sub(r"(?<=\s)#.*$", "", line)
        if re.match(r"\s*-?\s*name\s*:", line):
            continue  # nama langkah, bukan arahan
        for cmd in re.split(r"&&|\|\||;|\|", line):
            if RUNNER_TEST.search(cmd) or LANG_TEST.search(cmd):
                return True
            if JVM_TEST.search(cmd) and not JVM_SKIP.search(cmd):
                return True
            if PM_TEST.search(cmd):
                return True
            if TOOL_TEST.search(cmd) and not INSTALLING.search(cmd):
                return True
    return False


# Nama fail yang memang nama test.
UNIT_NAME = re.compile(r"(\.(test|spec|cy)\.[a-z]+$|^test_.+\.py$|^tests?\.py$|_spec\.rb$|Spec\.(scala|groovy|kt|hs)$|"
                       r"_test\.(py|go|rb|dart|ts|tsx|js|mjs|exs|rs|c|cc|cpp)$|Tests?\.(java|kt|cs|swift|php|scala|groovy)$)")
E2E_NAME = re.compile(r"\.cy\.[a-z]+$")
# Test yang ditulis dalam fail sumber itu sendiri (Rust).
INLINE_TEST = re.compile(r"#\[(?:cfg\(test\)|test|tokio::test)\]")
# Folder (segmen penuh dalam path) yang menandakan jenis test. Nama fail biasa seperti
# performance.ts atau simulate-physics.ts sengaja TIDAK dikira.
UNIT_DIRS = {"test", "tests", "__tests__"}
INTEG_DIRS = {"integration", "integration-tests", "integration_tests", "integ"}
E2E_DIRS = {"e2e", "end-to-end", "cypress", "playwright", "e2e-tests", "smoke", "integration_test",
            "androidtest", "uitests", "maestro", ".maestro"}
PERF_DIRS = {"perf", "bench", "benches", "benchmark", "benchmarks", "load-test", "load-tests",
             "loadtest", "loadtests", "k6"}
# Perkataan penuh sahaja: "integer" bukan integration, "loader"/"workload"/"download" bukan load test.
INTEG_WORD = re.compile(r"(?<![a-z])(integration|integ)(?![a-z])", re.I)
E2E_WORD = re.compile(r"(e2e|end-to-end|smoke)", re.I)
PERF_WORD = re.compile(r"(?<![a-z])(perf|performance|bench|benchmark|loadtest|load[_\-]test)(?![a-z])", re.I)
EXAMPLE_DIRS = {"examples", "example", "docs", "docs_src", "samples"}  # kod contoh, bukan test projek
PERF_FILE = re.compile(r"^(\.?lighthouserc(\.[a-z]+)?|\.size-limit(\.[a-z]+)?|k6\.[a-z]+)$", re.I)
UNIT_DEPS = re.compile(r"\b(vitest|jest|mocha|ava|jasmine|pytest|unittest|phpunit|rspec|junit|xunit|nunit)\b", re.I)
INTEG_DEPS = re.compile(r"\b(supertest|testcontainers|msw|pact|TestClient|WebApplicationFactory)\b")
# Import/penggunaan tool pemacu pelayar atau peranti.
E2E_CODE = re.compile(r"""(@playwright/test|["']playwright["']|\bfrom playwright\b|\bimport playwright\b|"""
                      r"""["']cypress["']|\bcy\.visit\(|["']puppeteer["']|\bselenium\b|\bwebdriverio\b|"""
                      r"""\btestcafe\b|["']detox["'])""", re.I)
PERF_CODE = re.compile(r"""(["']k6(/[a-z]+)?["']|\blighthouse\b|@lhci|\bartillery\b|\bautocannon\b|"""
                       r"""\blocust\b|pytest[-_]benchmark|size-limit|\bbundlesize\b|\btesting\.B\b|\bcriterion\b)""", re.I)


def readable(root, full):
    """Fail biasa sahaja (bukan FIFO atau peranti), dan bukan pautan ke luar repo."""
    try:
        if os.path.islink(full):
            top = os.path.realpath(root)
            if os.path.commonpath([top, os.path.realpath(full)]) != top:
                return False
        return stat.S_ISREG(os.stat(full).st_mode)
    except (OSError, ValueError):
        return False


def walk(root):
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            full = os.path.join(base, f)
            if not readable(root, full):
                continue
            yield os.path.relpath(full, root).replace(os.sep, "/"), full


def read(full):
    try:
        if os.path.getsize(full) > MAX_BYTES:
            return ""
        with open(full, "r", encoding="utf-8-sig", errors="ignore") as fh:
            return fh.read()
    except OSError:
        return ""


def gh_auto_trigger(text):
    """Benar kalau workflow GitHub Actions jalan sendiri pada push/PR (bukan manual atau berjadual sahaja)."""
    m = re.search(r"^[\"']?on[\"']?\s*:(.*?)(?=^[^\s#]|\Z)", text, re.M | re.S)
    if not m:
        return True  # tiada blok `on:` yang boleh dibaca: jangan teka
    return bool(re.search(r"\b(push|pull_request|pull_request_target|merge_group|workflow_call)\b", m.group(1)))


def add(bucket, item, cap=8):
    if item not in bucket and len(bucket) < cap:
        bucket.append(item)


def scan(root):
    ci, ci_tests, ci_manual, deploy = [], [], [], []
    ev = {"unit": [], "integration": [], "e2e": [], "perf": []}
    code_files = 0
    for rel, full in walk(root):
        name = os.path.basename(rel)
        if os.path.realpath(full) == SELF:
            continue  # skrip ini sendiri penuh kata kunci; jangan kira
        if PERF_FILE.match(name):
            add(ev["perf"], rel)
        ext = os.path.splitext(name)[1].lower()
        is_ci = False
        for pat, label in CI_FILES:
            if pat.match(rel):
                is_ci = True
                add(ci, f"{rel} ({label})")
                text = read(full)
                if runs_tests(text):
                    auto = label != "GitHub Actions" or gh_auto_trigger(text)
                    add(ci_tests if auto else ci_manual, rel)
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
        segs = {p.lower() for p in rel.split("/")[:-1]}
        if is_code and segs & EXAMPLE_DIRS:
            continue
        test_named = bool(UNIT_NAME.search(name))
        in_integ = bool(segs & INTEG_DIRS) or (test_named and bool(INTEG_WORD.search(name)))
        in_e2e = bool(segs & E2E_DIRS) or (test_named and bool(E2E_WORD.search(name))) or bool(E2E_NAME.search(name))
        in_perf = bool(segs & PERF_DIRS) or (test_named and bool(PERF_WORD.search(name)))
        if is_code:
            if in_integ or INTEG_DEPS.search(text):
                add(ev["integration"], rel)
            if in_e2e or E2E_CODE.search(text):
                add(ev["e2e"], rel)
            if in_perf or PERF_CODE.search(text):
                add(ev["perf"], rel)
            inline = ext == ".rs" and bool(INLINE_TEST.search(text))
            if (test_named or segs & UNIT_DIRS or inline) and not (in_integ or in_e2e or in_perf):
                add(ev["unit"], rel)
        if is_manifest:
            for key, pat in (("unit", UNIT_DEPS), ("integration", INTEG_DEPS), ("e2e", E2E_CODE), ("perf", PERF_CODE)):
                m = pat.search(text)
                if m:
                    add(ev[key], f"{rel} (sebut {m.group(0).strip(chr(34) + chr(39))})")
    return {"ci": ci, "ci_runs_tests": ci_tests, "ci_manual_only": ci_manual, "deploy": deploy, "code_files": code_files, **ev}


def status(found, partial=False):
    return "Tak ada" if not found else ("Separa" if partial else "Ada")


def report(r):
    rows = []
    if not r["ci"]:
        note = "tiada fail pipeline"
        if r["deploy"]:
            note += "; auto-deploy tanpa test: " + ", ".join(r["deploy"])
        rows.append(("CI/CD pipeline", "Tak ada", note))
    elif not r["ci_runs_tests"] and r["ci_manual_only"]:
        rows.append(("CI/CD pipeline", "Separa", "jalankan test tapi bukan pada push/PR (manual atau berjadual sahaja): "
                     + ", ".join(r["ci_manual_only"])))
    elif not r["ci_runs_tests"]:
        rows.append(("CI/CD pipeline", "Separa", "pipeline wujud tapi tak nampak arahan test: " + ", ".join(r["ci"])))
    elif not any("(sebut " not in x for k in ("unit", "integration", "e2e", "perf") for x in r[k]):
        rows.append(("CI/CD pipeline", "Separa", "ada arahan test dalam " + ", ".join(r["ci_runs_tests"])
                     + " tapi tiada fail test dijumpai dalam repo"))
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
    unknown = {a for a in sys.argv[1:] if a.startswith("--")} - {"--json"}
    if unknown:
        sys.exit(f"Flag tak dikenali: {', '.join(sorted(unknown))}. Guna --json.")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = os.path.abspath(args[0] if args else ".")
    if not os.path.isdir(root):
        print(f"Bukan folder: {root}", file=sys.stderr)
        sys.exit(2)
    r = scan(root)
    print(json.dumps(r, indent=2, ensure_ascii=False) if "--json" in sys.argv else report(r))


if __name__ == "__main__":
    main()
