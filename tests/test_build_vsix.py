"""VSIX prive de l'extension VS Code (LT01-03) : structure, manifeste, contenu limite, reproductibilite."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "build_vsix.py"
VSX = "{http://schemas.microsoft.com/developer/vsx-schema/2011}"


class BuildVsixTests(unittest.TestCase):
    def setUp(self):
        self.output = Path(tempfile.mkdtemp(prefix=".tmp-vsix-test-", dir=ROOT))
        self.addCleanup(shutil.rmtree, self.output)
        self.package = json.loads((ROOT / "vscode" / "package.json").read_text(encoding="utf-8"))

    def build(self, *args):
        return subprocess.run([sys.executable, str(TOOL), "--output", str(self.output), *args],
                              capture_output=True, text=True, cwd=ROOT)

    def test_vsix_structure_and_manifest(self):
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stderr)
        target = Path(result.stdout.strip())
        self.assertEqual(target, self.output / f"forge-my-project-{self.package['version']}.vsix")
        with zipfile.ZipFile(target) as archive:
            names = archive.namelist()
            self.assertEqual(names[:2], ["[Content_Types].xml", "extension.vsixmanifest"])
            self.assertEqual(sorted(names[2:]), ["extension/README.md", "extension/media/forge.svg",
                                                 "extension/media/model.js", "extension/media/panel.css",
                                                 "extension/media/panel.js", "extension/package.json",
                                                 "extension/src/bridge.js", "extension/src/engine.js",
                                                 "extension/src/extension.js", "extension/src/panel.js",
                                                 "extension/src/preview.js"])
            self.assertEqual(archive.read("extension/package.json"), (ROOT / "vscode" / "package.json").read_bytes())
            manifest = ElementTree.fromstring(archive.read("extension.vsixmanifest"))
            identity = manifest.find(f"{VSX}Metadata/{VSX}Identity")
            self.assertEqual((identity.get("Id"), identity.get("Version"), identity.get("Publisher")),
                             (self.package["name"], self.package["version"], self.package["publisher"]))
            engine = manifest.find(f"{VSX}Metadata/{VSX}Properties/{VSX}Property")
            self.assertEqual(engine.get("Value"), self.package["engines"]["vscode"])
            types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
            self.assertEqual({d.get("Extension") for d in types}, {".json", ".js", ".md", ".css", ".svg", ".vsixmanifest"})
            self.assertFalse(any("test" in name for name in names))  # tests jamais livres

    def test_build_is_reproducible(self):
        first = Path(self.build().stdout.strip()).read_bytes()
        second = Path(self.build().stdout.strip()).read_bytes()
        self.assertEqual(first, second)

    def test_output_outside_the_repository_is_refused(self):
        result = subprocess.run([sys.executable, str(TOOL), "--output", str(ROOT.parent / "vsix-hors-depot")],
                                capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(result.returncode, 2)
        self.assertIn("dans le depot", result.stderr)
        self.assertFalse((ROOT.parent / "vsix-hors-depot").exists())

    def test_extension_has_no_npm_dependency(self):
        """Decision du 29/11/2026 : JavaScript sans dependance ; seuls les modules Node et l'API vscode."""
        self.assertNotIn("dependencies", self.package)
        self.assertNotIn("devDependencies", self.package)
        for source in [*(ROOT / "vscode" / "src").glob("*.js"), *(ROOT / "vscode" / "media").glob("*.js")]:
            for module in __import__("re").findall(r"require\('([^']+)'\)", source.read_text(encoding="utf-8")):
                with self.subTest(source=source.name, module=module):
                    self.assertTrue(module == "vscode" or module.startswith(("node:", "./")), module)


if __name__ == "__main__":
    unittest.main()
