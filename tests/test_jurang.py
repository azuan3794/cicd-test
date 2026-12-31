"""Ujian untuk bahagian yang mutation testing tunjukkan tak diuji."""
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_keselamatan import SCRIPT as KESELAMATAN, k, scan, fake, write  # noqa: E402
from test_semak import semak, scan as scan_semak  # noqa: E402

GH = ".github/workflows/ci.yml"


class Keselamatan(unittest.TestCase):
    def test_nilai_tetap_hanya_yang_nampak_macam_rahsia(self):
        nama = "api_" + "secret"
        r = scan({"a.py": f'{nama} = "q7Rt2mZp9LxV4bNc8sWd"\n'})
        self.assertEqual(len(r["mungkin_rahsia"]), 1)
        for value in ("your-q7Rt2mZp9LxV4bNc8sWd", "abcdefghijklmnopqrstuvwx", "123456789012345678901234"):
            r = scan({"a.py": f'{nama} = "{value}"\n'})
            self.assertEqual(r["mungkin_rahsia"], [], value)

    def test_nama_pemboleh_ubah_bergaris_bawah_atau_camel_case(self):
        for nama in ("JWT_" + "SECRET", "DB_" + "PASSWORD", "client" + "Secret", "OPENAI_" + "API_KEY", "my_access_" + "token"):
            r = scan({"a.py": f'{nama} = "q7Rt2mZp9LxV4bNc8sWd"\n'})
            self.assertEqual(len(r["mungkin_rahsia"]), 1, nama)

    def test_peraturan_terbuka_dalam_pelbagai_ejaan(self):
        self.assertTrue(scan({"database.rules.json": '{"rules": {".read": "true"}}'})["polisi_terbuka"])
        self.assertTrue(scan({"database.rules.json": '{"rules": {".write": true}}'})["polisi_terbuka"])
        self.assertTrue(scan({"infra/s3.tf": "BlockPublicAcls = false\n"})["storan_awam"])

    def test_kunci_ai_dalam_fail_html(self):
        r = scan({"index.html": '<script>fetch("https://api.openai.com/v1/chat/completions")</script>'})
        self.assertEqual(r["ai_di_front_end"], ["index.html"])

    def test_cli_json_dan_sejarah_dengan_nama_unikod(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            def git(*a):
                subprocess.run(["git", "-C", root, "-c", "user.name=t", "-c", "user.email=t@t.invalid", *a],
                               check=True, capture_output=True)
            git("init", "-q")
            write(root, {"kunci-é.py": f'K = "{fake("sk_" + "live_", 24)}"\n'})
            git("add", "-A"); git("commit", "-qm", "a")
            os.remove(os.path.join(root, "kunci-é.py"))
            git("add", "-A"); git("commit", "-qm", "b")
            r = json.loads(subprocess.run([sys.executable, KESELAMATAN, root, "--sejarah", "--json"],
                                          capture_output=True, text=True).stdout)
            self.assertTrue(r["sejarah_diimbas"])
            self.assertIn("kunci-é.py", " ".join(r["sejarah"]))


class Semak(unittest.TestCase):
    def test_ci_manual_sahaja_dilapor_separa(self):
        r = scan_semak({GH: "on: workflow_dispatch\njobs:\n  t:\n    steps:\n      - run: npm test\n",
                        "test_a.py": "def test_a(): pass\n"})
        self.assertIn("| CI/CD pipeline | Separa |", semak.report(r))
        self.assertIn("manual", semak.report(r))

    def test_performance_ikut_nama_fail_test(self):
        r = scan_semak({"tests/test_load_perf.py": "def test_a(): pass\n"})
        self.assertEqual(r["perf"], ["tests/test_load_perf.py"])
        self.assertEqual(r["unit"], [])

    def test_unit_test_dalam_fail_rust(self):
        r = scan_semak({"src/lib.rs": "#[cfg(test)]\nmod tests {\n  #[test]\n  fn a() {}\n}\n"})
        self.assertEqual(r["unit"], ["src/lib.rs"])

    def test_nota_deploy_bila_ada_ci(self):
        r = scan_semak({GH: "on: push\njobs:\n  t:\n    steps:\n      - run: npm test\n", "netlify.toml": "[build]\n"})
        self.assertIn("deploy menunggu CI", semak.report(r))


if __name__ == "__main__":
    unittest.main()
