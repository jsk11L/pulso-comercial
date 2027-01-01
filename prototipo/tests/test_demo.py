import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import build_demo
import reconcile


@unittest.skipUnless((reconcile.ROOT.parent / "Pulso-Comercial-Datos-Sinteticos.zip").is_file(), "optional full synthetic dataset not provided")
class DemoTests(unittest.TestCase):
    def test_build_and_javascript_reconciliation(self):
        result = build_demo.build(reconcile.ROOT.parent / "Pulso-Comercial-Datos-Sinteticos.zip",
                                  reconcile.ROOT / "generated" / "demo")
        self.assertEqual(result["status"], "PASS")
        run = subprocess.run(["node", "--test", str(build_demo.SOURCE / "test_model.cjs")],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_self_contained_and_repeatable_build(self):
        with tempfile.TemporaryDirectory(dir=reconcile.ROOT / "generated") as temporary:
            folder = Path(temporary)
            result = build_demo.build(reconcile.ROOT.parent / "Pulso-Comercial-Datos-Sinteticos.zip", folder)
            text = (folder / "index.html").read_text(encoding="utf-8")
            self.assertNotIn('__DATA__', text)
            self.assertNotIn('src="http', text)
            self.assertNotIn('href="http', text)
            self.assertIn("connect-src 'none'", text)
            self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), result["html_sha256"])
            self.assertEqual(result, build_demo.build(reconcile.ROOT.parent / "Pulso-Comercial-Datos-Sinteticos.zip", folder))


if __name__ == '__main__':
    unittest.main()
