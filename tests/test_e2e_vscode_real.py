"""Recette de l'extension dans VS Code reel (LT01-07) : lance vscode/e2e/launch.js (VS Code installe, ecran
virtuel, profil isole dans le depot). Actif avec FORGE_VSCODE_E2E=1 ; absent de la CI (VS Code non installe).
"""
import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENABLED = os.environ.get("FORGE_VSCODE_E2E") == "1" and shutil.which("node") and shutil.which("xvfb-run")


@unittest.skipUnless(ENABLED, "FORGE_VSCODE_E2E=1, node, xvfb-run et VS Code requis")
class RealVscodeTests(unittest.TestCase):
    def test_extension_in_real_vscode(self):
        result = subprocess.run(["node", str(ROOT / "vscode" / "e2e" / "launch.js")], cwd=ROOT,
                                capture_output=True, text=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"(\d+)/\1 verification\(s\) reussie\(s\)")
        self.assertEqual(list(ROOT.glob(".tmp-vscode-e2e-*")), [])  # profil isole supprime


if __name__ == "__main__":
    unittest.main()
