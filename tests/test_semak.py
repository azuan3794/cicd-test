"""Ujian pengimbas: bina repo tiruan dan semak status setiap lapisan."""
import importlib.util
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "semak", os.path.join(HERE, "..", "skills", "semak-cicd-test", "scripts", "semak.py"))
semak = importlib.util.module_from_spec(spec)
spec.loader.exec_module(semak)


def scan(files):
    with tempfile.TemporaryDirectory() as root:
        for rel, text in files.items():
            full = os.path.join(root, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as fh:
                fh.write(text)
        return semak.scan(root)


class TiadaSalahKesan(unittest.TestCase):
    def test_nama_fail_biasa_bukan_test(self):
        r = scan({
            "src/performance.ts": "export const now = () => performance.now();",
            "src/contracts/Token.ts": "export class Token {}",
            "src/latest.ts": 'export const jester = "toxic contest";',
            "src/spec/schema.ts": "export const spec = {};",
            "src/simulate-physics.ts": "export function step(){}",
            "package.json": '{"scripts":{"build":"vite build"},"dependencies":{"react":"18"}}',
        })
        for layer in ("unit", "integration", "e2e", "perf"):
            self.assertEqual(r[layer], [], layer)

    def test_ci_tanpa_test_bukan_ci_test(self):
        r = scan({".github/workflows/deploy.yml": "run: npm run build && npm run deploy-latest"})
        self.assertEqual(len(r["ci"]), 1)
        self.assertEqual(r["ci_runs_tests"], [])

    def test_ci_unittest_dikira_test(self):
        r = scan({".github/workflows/ci.yml": "run: python3 -m unittest discover -s tests -v"})
        self.assertEqual(r["ci_runs_tests"], [".github/workflows/ci.yml"])

    def test_workflow_manual_sahaja_ialah_separa(self):
        r = scan({".github/workflows/t.yml": "on:\n  workflow_dispatch:\n  schedule:\n    - cron: '0 0 * * *'\njobs:\n  t:\n    steps:\n      - name: push image\n        run: npm test\n"})
        self.assertEqual(r["ci_runs_tests"], [])
        self.assertEqual(r["ci_manual_only"], [".github/workflows/t.yml"])
        self.assertIn("| CI/CD pipeline | Separa |", semak.report(r))

    def test_bentuk_pencetus_push(self):
        for on in ("on: push", "on: [push, pull_request]", "'on':\n  pull_request:\n    branches: [main]", "on:\n  workflow_call:"):
            r = scan({".github/workflows/t.yml": on + "\njobs:\n  t:\n    steps:\n      - run: pytest\n"})
            self.assertEqual(r["ci_runs_tests"], [".github/workflows/t.yml"], on)

    def test_repo_tanpa_kod(self):
        r = scan({"README.md": "# hi"})
        self.assertEqual(r["code_files"], 0)
        self.assertIn("mungkin tak perlukan test", semak.report(r))


class KesanYangAda(unittest.TestCase):
    def test_semua_lapisan(self):
        r = scan({
            "src/sum.test.ts": 'import {test} from "vitest";',
            "tests/integration/api.test.ts": 'import request from "supertest";',
            "e2e/checkout.spec.ts": 'import { test } from "@playwright/test";',
            "perf/load.js": 'import http from "k6/http";',
            ".gitlab-ci.yml": "test: {script: [npm test]}",
        })
        self.assertEqual(r["unit"], ["src/sum.test.ts"])
        self.assertEqual(r["integration"], ["tests/integration/api.test.ts"])
        self.assertEqual(r["e2e"], ["e2e/checkout.spec.ts"])
        self.assertEqual(r["perf"], ["perf/load.js"])
        self.assertEqual(r["ci_runs_tests"], [".gitlab-ci.yml"])

    def test_python_dan_go(self):
        r = scan({"tests/test_calc.py": "def test_add(): assert True", "pkg/x_test.go": "package pkg"})
        self.assertEqual(sorted(r["unit"]), ["pkg/x_test.go", "tests/test_calc.py"])

    def test_e2e_ikut_import_walau_nama_luar_biasa(self):
        r = scan({"scripts/simulate.mjs": 'const { chromium } = require("playwright");'})
        self.assertEqual(r["e2e"], ["scripts/simulate.mjs"])

    def test_nama_fail_berakhiran_jenis(self):
        r = scan({"src/api.integration.test.js": "x", "src/home.e2e.spec.ts": "x", "lighthouserc.json": "{}"})
        self.assertEqual(r["integration"], ["src/api.integration.test.js"])
        self.assertEqual(r["e2e"], ["src/home.e2e.spec.ts"])
        self.assertEqual(r["perf"], ["lighthouserc.json"])
        self.assertEqual(r["unit"], [])

    def test_tool_disebut_tanpa_fail_ialah_separa(self):
        r = scan({"src/app.js": "x", "package.json": '{"devDependencies":{"jest":"29"}}'})
        self.assertIn("| Unit test | Separa |", semak.report(r))


if __name__ == "__main__":
    unittest.main()
