#!/usr/bin/env python3
"""Soak test: uji pengimbas berulang-ulang, dari mudah ke susah, sehingga masa tamat.

Guna:  python3 tests/soak.py --minit 60 --log sim-report/soak.jsonl
Peringkat:
  2  metamorfik  ubah bentuk senario simulator; status tak patut berubah
  3  fuzz        fail rawak/jahat; pengimbas tak boleh ranap atau lambat
Setiap masalah unik ditulis sekali ke log (JSON satu baris).
"""
import argparse
import importlib.util
import json
import os
import random
import subprocess
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))


def load_sim():
    spec = importlib.util.spec_from_file_location("simulate", os.path.join(HERE, "simulate.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sim = load_sim()
CODE = (".js", ".ts", ".tsx", ".jsx", ".mjs", ".py", ".go", ".rb", ".php", ".rs", ".java", ".kt", ".dart")
CI_ROOT = (".github/", ".gitlab-ci.yml", ".circleci/")
COMMENT = {".py": "#", ".rb": "#"}
NOISE_TEXT = ("# Nota\nJalankan `npm test` sebelum deploy. TODO: tambah auth dan rate limit.\n"
              "Contoh: CREATE TABLE users; app.get('/admin'); allow read, write: if true;\n")


def ext(rel):
    return os.path.splitext(rel)[1].lower()


def t_crlf(files, rng):
    return {k: v.replace("\n", "\r\n") for k, v in files.items()}


def t_bom(files, rng):
    return {k: ("\ufeff" + v if ext(k) in CODE + (".sql", ".yml", ".rules") else v) for k, v in files.items()}


def nest(prefix):
    def move(files, rng):
        return {(k if k.startswith(CI_ROOT) else prefix + k): v for k, v in files.items()}
    return move


def t_noise(files, rng):
    out = dict(files)
    out["docs/nota.md"] = NOISE_TEXT
    out["NOTES.txt"] = NOISE_TEXT
    out["public/styles.css"] = ".test-runner .auth-limit { content: 'npm test' }\n"
    return out


def t_comments(files, rng):
    """Komen penuh perkataan pencetus: komen tak patut mengubah keputusan."""
    words = ["TODO: add auth and session checks and rate limit later", "app.get('/admin', handler)",
             "describe the test with playwright and k6", "create table ghost (id int);", "npm test"]
    out = {}
    for k, v in files.items():
        e = ext(k)
        if e in CODE and not (e == ".php" or v.startswith(("#!", '"use server"'))):
            mark = COMMENT.get(e, "//")
            v = v + "\n" + "\n".join(f"{mark} {w}" for w in rng.sample(words, 3)) + "\n"
        elif e == ".sql":
            v = v + "\n-- create table ghost (id int);\n-- alter table notes disable row level security;\n"
        elif e in (".yml", ".yaml"):
            v = v + "\n# npm test && pytest && go test ./...\n"
        out[k] = v
    return out


def t_sql_case(files, rng):
    return {k: (v.swapcase() if ext(k) == ".sql" and "'" not in v and '"' not in v else v) for k, v in files.items()}


def t_order(files, rng):
    items = list(files.items())
    rng.shuffle(items)
    return dict(items)


TRANSFORMS = [("crlf", t_crlf), ("bom", t_bom), ("monorepo apps/web", nest("apps/web/")),
              ("folder ada ruang dan unikod", nest("projek saya ü/")), ("fail bising", t_noise),
              ("komen mengelirukan", t_comments), ("SQL huruf terbalik", t_sql_case), ("susunan rawak", t_order)]


class Log:
    def __init__(self, path):
        self.path, self.seen = path, set()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                self.seen = {json.loads(line)["kunci"] for line in fh if line.strip()}

    def add(self, key, **info):
        if key in self.seen:
            return
        self.seen.add(key)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"kunci": key, **info}, ensure_ascii=False) + "\n")


def metamorphic(log, rng, scenarios, combo):
    """Setiap senario yang dijangka lulus mesti kekal lulus selepas diubah bentuk."""
    n = 0
    for s in scenarios:
        chosen = rng.sample(TRANSFORMS, combo)
        files = dict(s["files"])
        for _, fn in chosen:
            files = fn(files, rng)
        label = " + ".join(name for name, _ in chosen)
        try:
            bad = sim.run({**s, "files": files})
        except Exception:
            log.add(f"ranap|{label}|{s['name']}", tahap=2, butiran=traceback.format_exc()[-600:])
            continue
        n += 1
        for tool, row, want, got, evidence in bad:
            key = f"meta|{tool}|{row}|{want}->{got}|{s['name']}|{label if combo == 1 else ''}"
            log.add(key, tahap=2, senario=s["name"], ubah=label, alat=tool, baris=row, jangka=want, dapat=got,
                    bukti=evidence[:200])
    return n


PIECES = ["create table ", "enable row level security", "using (true)", "allow read", ":", "if ", "true", ";", "app.get(\"/",
          "npm ", "test", "run ", "&& ", "password", "=", "\"", "'", "(", ")", "[", "]", "{", "}", "\\", "/", "*", "--", "#",
          "eyJ", "sk_", "live_", "AIza", "://", "@", "postgres", ".", "-", "_", " ", "\n", "\t", "a", "A", "0", "é", "🙂", "\x00",
          "on:", "push", "createBucket(", "public", "router.", ".use(", "def ", "request", "mvn ", "gradle "]
NAMES = ["a.ts", "api/x.ts", "app/api/y/route.ts", "db/s.sql", "firestore.rules", "database.rules.json", "package.json",
         ".github/workflows/ci.yml", "Makefile", ".env", "server.js", "views.py", "tests/t.py", "x.html", "main.go",
         "storage.rules", "middleware.ts", "Jenkinsfile", "docker-compose.yml"]
# Input panjang berulang yang biasa mencetuskan regex lambat (catastrophic backtracking).
HOSTILE = ["a" * 200000, "create table " * 20000, "npm " * 20000, "npm test " + " -r" * 20000, "createBucket(" * 20000,
           "insert into storage.buckets " * 8000, "app.use(" * 20000, "password=" * 20000, "\\b" * 50000, " " * 200000,
           "export default {" * 10000, "\n" * 200000, "eyJ" + "a." * 50000, "postgres://" + "a:" * 40000,
           "-- " * 50000, "/*" * 50000, "mvn " * 20000, "on:\n" * 30000, "class A < " * 20000, "allow " + "read, " * 30000,
           "xoxb-" * 30000, "def x(request" * 15000, '"' * 200000, "VITE_" * 40000, "alter table a " * 15000]


def write(root, rel, data):
    full = os.path.join(root, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as fh:
        fh.write(data)


def scan_both(root, limit=20):
    """Jalankan kedua-dua pengimbas sebagai proses berasingan; pulangkan senarai masalah."""
    problems = []
    for tool, args in (("semak", []), ("keselamatan", ["--strict"])):
        script = os.path.join(sim.SCRIPTS, tool + ".py")
        start = time.time()
        try:
            p = subprocess.run([sys.executable, script, root, *args], capture_output=True, timeout=limit)
        except subprocess.TimeoutExpired:
            problems.append((tool, "lambat", f"lebih {limit}s"))
            continue
        if p.returncode not in (0, 1) or b"Traceback" in p.stderr:
            problems.append((tool, "ranap", p.stderr.decode(errors="ignore")[-600:]))
        elif time.time() - start > 5:
            problems.append((tool, "lambat", f"{time.time() - start:.1f}s"))
    return problems


def hostile(log):
    for i, text in enumerate(HOSTILE):
        for name in NAMES:
            with tempfile.TemporaryDirectory() as root:
                write(root, name, text.encode())
                for tool, kind, detail in scan_both(root):
                    log.add(f"{kind}|{tool}|{text[:20]!r}|{name}", tahap=3, alat=tool, jenis=kind, input=text[:30],
                            fail=name, butiran=detail)


def fuzz(log, rng, rounds):
    for _ in range(rounds):
        with tempfile.TemporaryDirectory() as root:
            used = {}
            for name in rng.sample(NAMES, rng.randint(1, 6)):
                if rng.random() < 0.1:
                    data = os.urandom(rng.randint(0, 4000))
                else:
                    data = "".join(rng.choice(PIECES) for _ in range(rng.randint(0, 600))).encode("utf-8", "surrogatepass")
                used[name] = data
                write(root, name, data)
            if rng.random() < 0.05:
                os.symlink(root, os.path.join(root, "gelung"))
                os.symlink("/tiada/wujud", os.path.join(root, "putus.ts"))
            for tool, kind, detail in scan_both(root):
                sample = {k: v[:200].decode(errors="replace") for k, v in used.items()}
                log.add(f"{kind}|{tool}|{detail.strip().splitlines()[-1][:120]}", tahap=3, alat=tool, jenis=kind,
                        butiran=detail, contoh=sample)


def odd_repos(log):
    """Keadaan sistem fail pelik."""
    cases = {
        "fifo": lambda r: os.mkfifo(os.path.join(r, "paip.ts")),
        "folder bernama .env": lambda r: os.mkdir(os.path.join(r, ".env")),
        "folder bernama ci.yml": lambda r: os.makedirs(os.path.join(r, ".github/workflows/ci.yml")),
        "nama fail bukan UTF-8": lambda r: open(os.path.join(os.fsencode(r), b"\xff\xfe.ts"), "wb").write(b"password='x'"),
        "symlink ke /dev/zero": lambda r: os.symlink("/dev/zero", os.path.join(r, "z.ts")),
        "symlink ke luar repo": lambda r: os.symlink("/etc/hostname", os.path.join(r, "h.ts")),
        "git rosak": lambda r: (os.mkdir(os.path.join(r, ".git")), write(r, ".git/HEAD", b"sampah")),
        "repo kosong": lambda r: None,
        "path sangat dalam": lambda r: write(r, "a/" * 60 + "x.ts", b"export {}"),
    }
    for name, make in cases.items():
        with tempfile.TemporaryDirectory() as root:
            make(root)
            for tool, kind, detail in scan_both(root, limit=15):
                log.add(f"{kind}|{tool}|{name}", tahap=3, alat=tool, jenis=kind, kes=name, butiran=detail)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minit", type=float, default=10)
    ap.add_argument("--log", default=os.path.join(HERE, "..", "sim-report", "soak.jsonl"))
    ap.add_argument("--benih", type=int, default=1)
    a = ap.parse_args()
    log, rng, end = Log(a.log), random.Random(a.benih), time.time() + a.minit * 60
    scenarios = sim.SCENARIOS
    stats = {"pusingan": 0, "metamorfik": 0, "fuzz": 0}

    for t in TRANSFORMS:  # setiap ubah bentuk satu-satu dahulu
        saved = TRANSFORMS[:]
        TRANSFORMS[:] = [t]
        stats["metamorfik"] += metamorphic(log, rng, scenarios, 1)
        TRANSFORMS[:] = saved
    odd_repos(log)
    hostile(log)
    while time.time() < end:
        stats["metamorfik"] += metamorphic(log, rng, scenarios, rng.randint(2, 4))
        fuzz(log, rng, 150)
        stats["fuzz"] += 150
        stats["pusingan"] += 1
        print(f"{time.strftime('%H:%M:%S')} UTC pusingan {stats['pusingan']}: {stats['metamorfik']} metamorfik, "
              f"{stats['fuzz']} fuzz, {len(log.seen)} masalah unik", flush=True)
    print(json.dumps({**stats, "masalah_unik": len(log.seen)}))


if __name__ == "__main__":
    main()
