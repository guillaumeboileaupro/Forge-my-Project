"""Option Code Execution MCP dans les projets generes (issue #75, CE-05)."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from forge.config.answers import AnswersError, parse_answers
from forge.config.catalog import load_catalog
from forge.config.spec import SpecError, parse_spec
from forge.generator.render import generate
from forge.pipeline import run as run_pipeline

ROOT = Path(__file__).resolve().parent.parent
FAKE = str(ROOT / "tests" / "fixtures" / "fake_mcp_server.py")
RUNNER_SOURCE = ROOT / "templates" / "mcp" / "runner"
WEB = {"name": "shop-web", "project_type": "web", "agents": ["claude", "codex"],
       "technologies": ["node", "typescript", "react", "vitest"], "mcp_servers": ["github", "playwright"]}
PY = {"name": "stock-lib", "project_type": "library", "agents": ["codex"],
      "technologies": ["python", "pytest", "ruff"], "mcp_servers": ["github"]}
SECRET = re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_|Bearer [A-Za-z0-9])")
RUNNER_FILES = {"tools/mcp_runner/mcp_run.py"} | {
    "tools/mcp_runner/forge_mcp_runner/%s.py" % name
    for name in ("__init__", "__main__", "catalog", "child", "cli", "client", "policy", "runner")}


def files(spec):
    return generate(spec)[1]


def enabled(spec):
    return dict(spec, options={"code_execution": True})


class OptionTests(unittest.TestCase):
    def test_disabled_by_default_and_without_option_output_is_unchanged(self):
        self.assertFalse(parse_spec(WEB).options["code_execution"])
        plain = files(WEB)
        self.assertEqual(plain, files(dict(WEB, options={"code_execution": False})))
        self.assertFalse([p for p in plain if "mcp_runner" in p or "mcp-code-execution" in p])
        self.assertNotIn("Code Execution", plain["docs/MCP.md"])

    def test_requires_a_selected_mcp_server(self):
        with self.assertRaises(SpecError):
            parse_spec(dict(WEB, mcp_servers=[], options={"code_execution": True}))
        with self.assertRaises(AnswersError):
            parse_answers(dict(WEB, mcp_servers=[], options={"code_execution": True}), load_catalog())
        self.assertTrue(parse_answers(enabled(WEB), load_catalog())["options"]["code_execution"])

    def test_generated_files_per_agent(self):
        out = files(enabled(WEB))
        self.assertTrue(RUNNER_FILES <= set(out))
        for path in (".claude/skills/mcp-code-execution/SKILL.md", ".agents/skills/mcp-code-execution/SKILL.md"):
            self.assertTrue(out[path].startswith("---\nname: mcp-code-execution\ndescription: "))
            self.assertIn("`github` `playwright`", out[path])
        codex_only = files(enabled(PY))
        self.assertIn(".agents/skills/mcp-code-execution/SKILL.md", codex_only)
        self.assertNotIn(".claude/skills/mcp-code-execution/SKILL.md", codex_only)
        self.assertNotIn(".mcp.json", codex_only)  # le runner a sa propre configuration
        self.assertIn("tools/mcp_runner/servers.json", codex_only)
        self.assertIn("## Code Execution (optionnel)", out["docs/MCP.md"])
        self.assertIn("Code Execution MCP", out["AGENTS.md"])

    def test_runner_is_rendered_verbatim(self):
        out = files(enabled(WEB))
        for path in RUNNER_FILES:
            source = RUNNER_SOURCE / (path[len("tools/mcp_runner/"):] + ".tmpl")
            self.assertEqual(out[path], source.read_text(encoding="utf-8"), path)

    def test_configuration_policy_and_no_secret(self):
        out = files(enabled(WEB))
        servers = json.loads(out["tools/mcp_runner/servers.json"])["mcpServers"]
        self.assertEqual(servers, json.loads(out[".mcp.json"])["mcpServers"])
        self.assertEqual(servers["github"]["headers"]["Authorization"], "Bearer ${GITHUB_PERSONAL_ACCESS_TOKEN}")
        policy = json.loads(out["tools/mcp_runner/policy.json"])
        self.assertEqual(policy, {"allow": ["github.*", "playwright.*"], "sensitive": []})
        for path, content in out.items():
            self.assertIsNone(SECRET.search(content), path)

    def test_full_pipeline_has_no_blocking_diagnostic(self):
        for spec in (enabled(PY), enabled(WEB)):
            with self.subTest(name=spec["name"]):
                result = run_pipeline(spec)
                self.assertTrue(result.as_dict()["ok"], [d.message for d in result.diagnostics
                                                         if d.severity.value == "error"])

    def test_python_project_excludes_runner_from_ruff_only_with_option(self):
        self.assertIn('extend-exclude = ["tools/mcp_runner"]', files(enabled(PY))["pyproject.toml"])
        self.assertNotIn("mcp_runner", files(PY)["pyproject.toml"])


class GeneratedRunnerTests(unittest.TestCase):
    """Le runner genere fonctionne tel quel, lance comme le decrit le skill."""

    def test_search_and_run_from_generated_project(self):
        out = files(enabled(WEB))
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as folder:
            root = Path(folder)
            for path in RUNNER_FILES:
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text(out[path], encoding="utf-8")
            (root / "tools/mcp_runner/servers.json").write_text(json.dumps(
                {"mcpServers": {"fake": {"type": "stdio", "command": sys.executable, "args": [FAKE, "stdio"]}}}))
            (root / "tools/mcp_runner/policy.json").write_text(json.dumps({"allow": ["fake.*"], "sensitive": []}))
            (root / ".mcp-cache").mkdir()
            (root / ".mcp-cache/script.py").write_text(
                'items = tools.json(tools.call("fake.list_items", {"count": 1000}))["items"]\n'
                'result = {"count": len(items)}\n', encoding="utf-8")

            def run(*args):
                done = subprocess.run([sys.executable, "tools/mcp_runner/mcp_run.py", *args], cwd=root,
                                      capture_output=True, text=True, timeout=60)
                return done.returncode, json.loads(done.stdout)
            code, found = run("search", "items")
            self.assertEqual((code, found["tools"][0]["tool"]), (0, "fake.list_items"))
            code, output = run("run", ".mcp-cache/script.py")
            self.assertEqual((code, output["result"]), (0, {"count": 1000}))
            code, refused = run("run", ".mcp-cache/script.py", "--max-calls", "0")
            self.assertEqual((code, refused["error"]["kind"]), (1, "max_calls"))
            self.assertEqual((root / ".mcp-cache/.gitignore").read_text(), "*\n")


if __name__ == "__main__":
    unittest.main()
