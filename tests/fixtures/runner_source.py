"""Extrait les sources du runner (templates/mcp/runner/**/*.py.tmpl) dans un dossier temporaire importable.

Les templates du moteur portent l'extension .tmpl ; le runner est rendu tel quel
dans les projets generes (tools/mcp_runner/). Les tests l'importent depuis cette copie.
"""
import atexit
import os
import sys
import tempfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent.parent / "templates" / "mcp" / "runner"
_FOLDER = tempfile.TemporaryDirectory(prefix="forge-runner-", dir=os.environ.get("TMPDIR"))
RUNNER = Path(_FOLDER.name)
atexit.register(_FOLDER.cleanup)

for template in SOURCE.rglob("*.py.tmpl"):
    target = RUNNER / template.relative_to(SOURCE).with_suffix("")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
sys.path.insert(0, str(RUNNER))
