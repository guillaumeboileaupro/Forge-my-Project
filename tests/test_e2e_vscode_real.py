"""Recette de l'extension dans VS Code reel (LT01-07) : lance vscode/e2e/launch.js (VS Code installe, ecran
virtuel, profil isole dans le depot), depuis le dossier source puis sur le VSIX installe (LT01-08, livraison).
Actif avec FORGE_VSCODE_E2E=1 ; absent de la CI (VS Code non installe).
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
    def run_launcher(self, *args):
        result = subprocess.run(["node", str(ROOT / "vscode" / "e2e" / "launch.js"), *args], cwd=ROOT,
                                capture_output=True, text=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"(\d+)/\1 verification\(s\) reussie\(s\)")
        self.assertEqual(list(ROOT.glob(".tmp-vscode-e2e-*")), [])  # profil isole supprime
        return result.stdout

    def test_extension_in_real_vscode(self):
        self.run_launcher()

    def test_installed_vsix_in_real_vscode(self):
        output = self.run_launcher("--vsix")
        self.assertRegex(output, r"VSIX installe : forge-my-project-[\d.]+\.vsix")


if __name__ == "__main__":
    unittest.main()
