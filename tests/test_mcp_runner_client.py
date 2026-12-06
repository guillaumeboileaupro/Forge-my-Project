"""Client MCP minimal du runner de Code Execution (issue #75, CE-02), contre un serveur simule."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))
import runner_source  # noqa: E402,F401  (rend forge_mcp_runner importable)

from forge_mcp_runner.client import (  # noqa: E402
    HttpSession, McpError, StdioSession, connect, load_servers)
import fake_mcp_server  # noqa: E402

FAKE = str(ROOT / "tests" / "fixtures" / "fake_mcp_server.py")
TOKEN = "ghp_" + "Z" * 36


def stdio(*flags):
    return {"type": "stdio", "command": sys.executable, "args": [FAKE, "stdio", *flags]}


class StdioTests(unittest.TestCase):
    def test_discovery_paginates_and_keeps_annotations(self):
        with connect(stdio()) as session:
            tools = session.list_tools()
            self.assertEqual(session.server_info["name"], "fake-mcp")
        self.assertEqual([t["name"] for t in tools], [t["name"] for t in fake_mcp_server.TOOLS])
        destructive = [t["name"] for t in tools if t.get("annotations", {}).get("destructiveHint")]
        self.assertEqual(destructive, ["delete_item"])

    def test_chained_calls_in_one_session(self):
        with connect(stdio()) as session:
            first = session.call_tool("echo", {"text": "bonjour"})
            items = session.call_tool("list_items", {"count": 3})
        self.assertEqual(first["content"][0]["text"], "bonjour")
        self.assertEqual(len(items["structuredContent"]["items"]), 3)

    def test_tool_error_is_reported_not_raised(self):
        with connect(stdio()) as session:
            self.assertTrue(session.call_tool("fail")["isError"])

    def test_unknown_tool_and_invalid_arguments_are_explicit(self):
        with connect(stdio()) as session:
            with self.assertRaises(McpError) as unknown:
                session.call_tool("absent", {})
            self.assertEqual(unknown.exception.kind, "server_error")
            self.assertIn("outil inconnu", str(unknown.exception))
            with self.assertRaises(McpError) as bad:
                session.call_tool("echo", ["pas", "un", "objet"])
            self.assertEqual(bad.exception.kind, "invalid_argument")

    def test_noise_lines_and_server_ping_are_handled(self):
        with connect(stdio("--noise", "--ping")) as session:
            self.assertEqual(session.call_tool("echo", {"text": "ok"})["content"][0]["text"], "ok")

    def test_timeout_stops_the_server(self):
        session = connect(stdio(), timeout=5)
        started = time.monotonic()
        with self.assertRaises(McpError) as error:
            session.call_tool("slow", {"seconds": 5}, timeout=0.3)
        self.assertEqual(error.exception.kind, "timeout")
        self.assertLess(time.monotonic() - started, 4.5)
        self.assertIsNotNone(session._proc.poll())

    def test_oversized_message_is_refused(self):
        with connect(stdio(), max_message=2000) as session:
            with self.assertRaises(McpError) as error:
                session.call_tool("list_items", {"count": 500})
        self.assertEqual(error.exception.kind, "too_large")

    def test_server_crash_and_missing_command(self):
        with connect(stdio("--crash-on", "echo")) as session:
            with self.assertRaises(McpError) as crash:
                session.call_tool("echo", {"text": "x"})
        self.assertEqual(crash.exception.kind, "server_unavailable")
        with self.assertRaises(McpError) as missing:
            StdioSession("/nonexistent/forge-mcp-server")
        self.assertEqual(missing.exception.kind, "server_unavailable")


class HttpTests(unittest.TestCase):
    def start(self, **options):
        server, url, seen = fake_mcp_server.serve_http(**options)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return url, seen

    def entry(self, url):
        return {"type": "http", "url": url, "headers": {"Authorization": "Bearer ${FORGE_TEST_TOKEN}"}}

    def test_json_and_sse_responses_with_session_and_token(self):
        for sse in (False, True):
            with self.subTest(sse=sse):
                url, seen = self.start(sse=sse, token=TOKEN)
                with connect(self.entry(url), env={"FORGE_TEST_TOKEN": TOKEN}) as session:
                    self.assertEqual(len(session.list_tools()), len(fake_mcp_server.TOOLS))
                    self.assertEqual(session.call_tool("echo", {"text": "sse"})["content"][0]["text"], "sse")
                self.assertEqual(seen[0]["method"], "initialize")
                self.assertIsNone(seen[0]["session"])
                self.assertTrue(all(s["session"] == "sess-42" for s in seen[1:]))
                self.assertEqual(seen[-1]["version"], "2025-06-18")

    def test_missing_secret_is_named_never_valued(self):
        url, _ = self.start()
        with self.assertRaises(McpError) as error:
            connect(self.entry(url), env={})
        self.assertEqual(error.exception.kind, "missing_secret")
        self.assertIn("FORGE_TEST_TOKEN", str(error.exception))

    def test_rejected_token_never_appears_in_error(self):
        url, _ = self.start(token="autre-jeton")
        with self.assertRaises(McpError) as error:
            connect(self.entry(url), env={"FORGE_TEST_TOKEN": TOKEN})
        self.assertEqual(error.exception.kind, "server_error")
        self.assertNotIn(TOKEN, str(error.exception))

    def test_secret_masked_when_echoed_by_server(self):
        error = McpError("server_error", "jeton refuse : " + TOKEN, secrets=(TOKEN,))
        self.assertEqual(str(error), "jeton refuse : ***")

    def test_lookalike_hosts_are_not_loopback(self):
        for url in ("http://localhost.evil.example/mcp", "http://127.0.0.1.evil.example/mcp",
                    "http://evil.example/?h=localhost", "ftp://localhost/mcp", "https:///mcp"):
            with self.subTest(url=url), self.assertRaises(McpError) as error:
                HttpSession(url)
            self.assertEqual(error.exception.kind, "invalid_config")
        for url in ("http://localhost:8080/mcp", "http://127.0.0.1/mcp", "http://[::1]:9/mcp", "https://h.example/"):
            with self.subTest(url=url):
                HttpSession(url)

    def test_redirect_is_never_followed_with_the_token(self):
        target_url, target_seen = self.start()
        url, _ = self.start(redirect=target_url)
        with self.assertRaises(McpError) as error:
            connect(self.entry(url), env={"FORGE_TEST_TOKEN": TOKEN})
        self.assertEqual(error.exception.kind, "server_error")
        self.assertIn("302", str(error.exception))
        self.assertEqual(target_seen, [], "la cible de la redirection n'a recu aucune requete")

    def test_plain_http_refused_outside_loopback_and_unreachable_server(self):
        with self.assertRaises(McpError) as plain:
            HttpSession("http://example.com/mcp")
        self.assertEqual(plain.exception.kind, "invalid_config")
        with self.assertRaises(McpError) as down:
            connect({"type": "http", "url": "http://127.0.0.1:9/mcp"}, env={}, timeout=2)
        self.assertEqual(down.exception.kind, "server_unavailable")


class ConfigTests(unittest.TestCase):
    def test_load_servers_from_generated_mcp_json(self):
        from forge.mcp.catalog import load_mcp_catalog
        from forge.mcp.render import shared_config
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as folder:
            path = Path(folder) / ".mcp.json"
            path.write_text(shared_config(load_mcp_catalog().values()), encoding="utf-8")
            servers = load_servers(path)
        self.assertEqual(sorted(servers), ["github", "playwright"])
        self.assertEqual(servers["github"]["headers"]["Authorization"], "Bearer ${GITHUB_PERSONAL_ACCESS_TOKEN}")

    def test_invalid_configurations_are_explicit(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as folder:
            missing = Path(folder) / "absent.json"
            broken = Path(folder) / "broken.json"
            broken.write_text("{", encoding="utf-8")
            empty = Path(folder) / "empty.json"
            empty.write_text(json.dumps({"servers": {}}), encoding="utf-8")
            for path in (missing, broken, empty):
                with self.subTest(path=path.name), self.assertRaises(McpError) as error:
                    load_servers(path)
                self.assertEqual(error.exception.kind, "invalid_config")
        with self.assertRaises(McpError) as transport:
            connect({"type": "websocket"})
        self.assertEqual(transport.exception.kind, "invalid_config")


if __name__ == "__main__":
    unittest.main()
