"""Catalogue (CE-03) et runner (CE-04) de Code Execution MCP (issue #75), contre le serveur simule."""
import io
import json
import os
import sys
import tempfile
import textwrap
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))
import runner_source  # noqa: E402,F401  (rend forge_mcp_runner importable)

from forge_mcp_runner import cli  # noqa: E402
from forge_mcp_runner.catalog import Catalog, tools_fingerprint  # noqa: E402
from forge_mcp_runner.client import McpError, connect  # noqa: E402
from forge_mcp_runner.policy import Policy  # noqa: E402
from forge_mcp_runner.runner import Limits, Runner  # noqa: E402

FAKE = str(ROOT / "tests" / "fixtures" / "fake_mcp_server.py")
SERVERS = {"fake": {"type": "stdio", "command": sys.executable, "args": [FAKE, "stdio"]}}
TOKEN = "ghp_" + "Q" * 36


class Project(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cache = str(self.root / ".mcp-cache")

    def script(self, body, name="script.py"):
        path = self.root / name
        path.write_text(textwrap.dedent(body), encoding="utf-8")
        return str(path)

    def runner(self, allow=("fake.*",), sensitive=(), env=None, servers=SERVERS, **limits):
        return Runner(servers, Policy(allow, sensitive), self.cache, Limits(**limits), env=env, cwd=str(self.root))


class CatalogTests(Project):
    def test_search_returns_short_entries_and_describe_loads_schema(self):
        catalog = Catalog(SERVERS, self.cache)
        catalog.refresh()
        hits = catalog.search("element liste")
        self.assertEqual(hits[0], {"tool": "fake.list_items",
                                   "description": "Liste des elements numerotes (gros resultat).", "read_only": True})
        self.assertNotIn("inputSchema", json.dumps(hits))
        detail = catalog.describe("fake.delete_item")
        self.assertEqual(detail["inputSchema"]["required"], ["id"])
        self.assertFalse(detail["read_only"])
        with self.assertRaises(McpError) as error:
            catalog.describe("fake.absent")
        self.assertEqual(error.exception.kind, "unknown_tool")
        self.assertEqual(Path(self.cache, ".gitignore").read_text(), "*\n")

    def test_cache_is_reused_then_invalidated(self):
        connections = []

        def counting(entry, **options):
            connections.append(1)
            return connect(entry, **options)
        now = [1000.0]
        Catalog(SERVERS, self.cache, counting, ttl=60, clock=lambda: now[0]).refresh()
        Catalog(SERVERS, self.cache, counting, ttl=60, clock=lambda: now[0]).refresh()
        self.assertEqual(len(connections), 1, "cache frais : pas de reconnexion")
        now[0] += 61
        Catalog(SERVERS, self.cache, counting, ttl=60, clock=lambda: now[0]).refresh()
        self.assertEqual(len(connections), 2, "cache expire")
        changed = {"fake": dict(SERVERS["fake"], args=[FAKE, "stdio", "--noise"])}
        Catalog(changed, self.cache, counting, ttl=60, clock=lambda: now[0]).refresh()
        self.assertEqual(len(connections), 3, "configuration modifiee")

    def test_observed_tool_list_change_is_detected(self):
        catalog = Catalog(SERVERS, self.cache)
        catalog.refresh()
        tools = catalog.tools("fake")
        self.assertFalse(catalog.update("fake", tools))
        self.assertTrue(catalog.update("fake", tools[:-1]))
        self.assertNotEqual(tools_fingerprint(tools), tools_fingerprint(tools[:-1]))
        self.assertEqual(len(Catalog(SERVERS, self.cache).tools("fake")), len(tools) - 1)

    def test_unavailable_server_does_not_block_others(self):
        servers = dict(SERVERS, down={"type": "stdio", "command": "/nonexistent/mcp"})
        catalog = Catalog(servers, self.cache)
        catalog.refresh()
        self.assertEqual(catalog.errors["down"]["kind"], "server_unavailable")
        self.assertTrue(catalog.search("echo"))


class RunnerTests(Project):
    def test_chained_calls_return_only_the_filtered_result(self):
        script = self.script("""
            items = tools.json(tools.call("fake.list_items", {"count": 2000}))["items"]
            echoed = tools.text(tools.call("fake.echo", {"text": "ok"}))
            print("visible seulement sur stderr", items[:3])
            result = {"count": len(items), "last": items[-1]["name"], "echo": echoed}
        """)
        output = self.runner().run(script)
        self.assertTrue(output["ok"], output)
        self.assertEqual(output["result"], {"count": 2000, "last": "element-1999", "echo": "ok"})
        self.assertFalse(output["truncated"])
        self.assertEqual([c["tool"] for c in output["calls"]], ["fake.list_items", "fake.echo"])
        self.assertGreater(output["calls"][0]["bytes"], 100000, "le gros resultat est reste dans le runner")
        self.assertLess(len(json.dumps(output)), 1000)

    def test_large_result_is_truncated(self):
        script = self.script('result = tools.json(tools.call("fake.list_items", {"count": 500}))')
        output = self.runner(max_output=300).run(script)
        self.assertTrue(output["ok"])
        self.assertTrue(output["truncated"])
        self.assertEqual(len(output["result"]), 300)

    def test_policy_refuses_unlisted_tools_without_connecting(self):
        script = self.script("""
            try:
                tools.call("fake.echo", {"text": "x"})
            except ToolError as error:
                result = error.kind
        """)
        servers = {"fake": {"type": "stdio", "command": "/nonexistent/mcp"}}
        output = self.runner(allow=("fake.list_*",), servers=servers).run(script)
        self.assertEqual(output["result"], "refused")
        self.assertEqual(output["calls"][0]["status"], "refused")

    def test_sensitive_tool_requires_explicit_confirmation(self):
        script = self.script('result = tools.text(tools.call("fake.delete_item", {"id": 7}))')
        refused = self.runner().run(script)
        self.assertFalse(refused["ok"])
        self.assertEqual(refused["error"]["kind"], "confirmation_required")
        self.assertIn("--confirm fake.delete_item", refused["error"]["message"])
        self.assertEqual(self.runner().run(script, confirmed=["fake.delete_item"])["result"], "supprime 7")
        echo = self.script('result = tools.text(tools.call("fake.echo", {"text": "x"}))', "echo.py")
        listed = self.runner(sensitive=("fake.echo",)).run(echo)
        self.assertEqual(listed["error"]["kind"], "confirmation_required")

    def test_explicit_errors(self):
        cases = {
            'tools.call("fake.fail")': "tool_error",
            'tools.call("fake.absent")': "unknown_tool",
            'tools.call("other.echo")': "refused",
            'tools.call("fake.echo", {})': "server_error",
            'raise ValueError("bogue")': "script_error",
            'result = object()': "invalid_result",
        }
        for body, kind in cases.items():
            with self.subTest(body=body):
                output = self.runner().run(self.script(body))
                self.assertFalse(output["ok"])
                self.assertEqual(output["error"]["kind"], kind, output)
        missing = self.runner().run(str(self.root / "absent.py"))
        self.assertEqual(missing["error"]["kind"], "invalid_argument")

    def test_call_count_limit(self):
        script = self.script("""
            for i in range(10):
                tools.call("fake.echo", {"text": str(i)})
        """)
        output = self.runner(max_calls=3).run(script)
        self.assertEqual(output["error"]["kind"], "max_calls")
        self.assertEqual(len(output["calls"]), 4)

    def test_timeout_kills_script_and_tool_call(self):
        for body in ("while True:\n    pass", 'tools.call("fake.slow", {"seconds": 10})'):
            with self.subTest(body=body):
                started = time.monotonic()
                output = self.runner(timeout=1).run(self.script(body))
                self.assertEqual(output["error"]["kind"], "timeout")
                self.assertLess(time.monotonic() - started, 6)

    @unittest.skipUnless(os.name == "posix", "limite memoire POSIX")
    def test_memory_limit(self):
        output = self.runner(memory_mb=200).run(self.script('data = bytearray(400 * 1024 * 1024)'))
        self.assertFalse(output["ok"])
        self.assertIn("MemoryError", output["error"]["message"])

    def test_script_sees_no_secret_and_secrets_are_masked(self):
        servers = dict(SERVERS, web={"type": "http", "url": "https://127.0.0.1:9/mcp",
                                     "headers": {"Authorization": "Bearer ${FORGE_TEST_TOKEN}"}})
        script = self.script("""
            import os
            result = {"env": sorted(os.environ), "echo": tools.text(tools.call("fake.echo", {"text": "%s"}))}
        """ % TOKEN)
        env = {"PATH": os.environ.get("PATH", ""), "FORGE_TEST_TOKEN": TOKEN}
        output = self.runner(env=env, servers=servers).run(script)
        self.assertTrue(output["ok"], output)
        self.assertNotIn("FORGE_TEST_TOKEN", output["result"]["env"])
        self.assertEqual(output["result"]["echo"], "***")
        self.assertNotIn(TOKEN, json.dumps(output))

    def test_log_has_no_arguments_nor_results(self):
        script = self.script('tools.call("fake.echo", {"text": "argument-prive"})\nresult = 1')
        self.runner().run(script)
        log = Path(self.cache, "calls.log").read_text(encoding="utf-8")
        entry = json.loads(log.splitlines()[0])
        self.assertEqual(sorted(entry), ["at", "bytes", "ms", "status", "tool"])
        self.assertNotIn("argument-prive", log)

    def test_policy_file_validation(self):
        path = self.root / "policy.json"
        self.assertFalse(Policy.load(str(path)).allowed("fake.echo"), "sans politique : tout est refuse")
        path.write_text(json.dumps({"allow": ["fake.*"], "sensitive": ["fake.echo"]}), encoding="utf-8")
        policy = Policy.load(str(path))
        self.assertTrue(policy.allowed("fake.echo"))
        for bad in ('{"allow": "fake.*"}', '{"allow": ["sans-point"]}', "[", "[]"):
            path.write_text(bad, encoding="utf-8")
            with self.subTest(bad=bad), self.assertRaises(McpError):
                Policy.load(str(path))


class CliTests(Project):
    def cli(self, *args):
        stream = io.StringIO()
        with redirect_stdout(stream):
            code = cli.main(["--root", str(self.root), "--config", ".mcp.json", "--policy", str(self.root / "policy.json"),
                             *args])
        return code, json.loads(stream.getvalue())

    def test_search_describe_run_end_to_end(self):
        (self.root / ".mcp.json").write_text(json.dumps({"mcpServers": SERVERS}), encoding="utf-8")
        (self.root / "policy.json").write_text(json.dumps({"allow": ["fake.*"]}), encoding="utf-8")
        code, found = self.cli("search", "echo")
        self.assertEqual((code, found["tools"][0]["tool"]), (0, "fake.echo"))
        code, detail = self.cli("describe", "fake.echo")
        self.assertEqual(detail["tool"]["inputSchema"]["required"], ["text"])
        self.script('result = tools.text(tools.call("fake.echo", {"text": "cli"}))')
        code, output = self.cli("run", "script.py")
        self.assertEqual((code, output["result"]), (0, "cli"))
        code, output = self.cli("run", "script.py", "--max-calls", "0")
        self.assertEqual((code, output["error"]["kind"]), (1, "max_calls"))

    def test_missing_configuration_is_a_structured_error(self):
        code, output = self.cli("search", "x")
        self.assertEqual((code, output["error"]["kind"]), (1, "invalid_config"))


if __name__ == "__main__":
    unittest.main()
