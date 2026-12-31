"""Ujian ketahanan: perkara yang pernah membuat pengimbas tergantung, ranap atau tersilap (dijumpai oleh soak.py)."""
import importlib.util
import os
import random
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("soak", os.path.join(HERE, "soak.py"))
soak = importlib.util.module_from_spec(spec)
spec.loader.exec_module(soak)


class Tahan(unittest.TestCase):
    @unittest.skipUnless(hasattr(os, "mkfifo") and os.path.exists("/dev/zero"), "perlu Unix")
    def test_fifo_dan_peranti_tak_menggantung(self):
        with tempfile.TemporaryDirectory() as root:
            os.mkfifo(os.path.join(root, "paip.ts"))
            os.symlink("/dev/zero", os.path.join(root, "sifar.ts"))
            self.assertEqual(soak.scan_both(root, limit=15), [])

    def test_input_besar_berulang_siap_cepat(self):
        cases = {"a.ts": ["createBucket(" * 20000, "export default {" * 10000, "\n" * 200000],
                 "db/s.sql": ["insert into storage.buckets " * 8000],
                 "Jenkinsfile": [" " * 200000, "mvn " * 20000]}
        for name, texts in cases.items():
            for text in texts:
                with tempfile.TemporaryDirectory() as root:
                    soak.write(root, name, text.encode())
                    self.assertEqual(soak.scan_both(root, limit=15), [], (name, text[:20]))

    def test_pautan_ke_luar_repo_diabaikan(self):
        with tempfile.TemporaryDirectory() as outside, tempfile.TemporaryDirectory() as root:
            soak.write(outside, "k.txt", ("sk_" + "live_" + "a" * 24).encode())
            os.symlink(os.path.join(outside, "k.txt"), os.path.join(root, "a.ts"))
            p = subprocess.run([sys.executable, os.path.join(soak.sim.SCRIPTS, "keselamatan.py"), root, "--strict"],
                               capture_output=True)
            self.assertEqual(p.returncode, 0)

    def test_ubah_bentuk_tak_mengubah_keputusan(self):
        """Setiap ubah bentuk (CRLF, BOM, monorepo, unikod, komen) pada setiap senario simulator."""
        rng = random.Random(0)
        for name, transform in soak.TRANSFORMS:
            for s in soak.sim.SCENARIOS:
                files = transform(dict(s["files"]), rng)
                self.assertEqual(soak.sim.run({**s, "files": files}), [], f"{name}: {s['name']}")


if __name__ == "__main__":
    unittest.main()
