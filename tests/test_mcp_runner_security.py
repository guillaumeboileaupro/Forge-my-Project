"""Securite du runner de Code Execution MCP (issue #75, CE-06) : scripts hostiles ou maladroits.

Chaque test decrit une tentative et la parade attendue. Le modele de menace complet
(ce que le runner protege, et ce qu'il laisse au bac a sable natif de l'agent) est
documente dans docs/ISSUE75_CODE_EXECUTION_SCOPING.md, section 6.
"""
import json
import os
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))
import runner_source  # noqa: E402,F401  (rend forge_mcp_runner importable)

from forge_mcp_runner.catalog import Catalog  # noqa: E402
from forge_mcp_runner.client import McpError  # noqa: E402
from forge_mcp_runner.policy import Policy  # noqa: E402
from forge_mcp_runner.runner import Limits, Runner  # noqa: E402

FAKE = str(ROOT / "tests" / "fixtures" / "fake_mcp_server.py")
SERVERS = {"fake": {"type": "stdio", "command": sys.executable, "args": [FAKE, "stdio"]}}
TOKEN = "ghp_" + "S" * 36


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:  # processus termine mais pas encore recolte (zombie) : considere comme arrete
        with open("/proc/%d/stat" % pid) as handle:
            return handle.read().split(")")[-1].split()[0] != "Z"
    except OSError:
        return True


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cache = str(self.root / ".mcp-cache")

    def run_script(self, body, allow=("fake.*",), env=None, servers=SERVERS, confirmed=(), **limits):
        path = self.root / "script.py"
        path.write_text(textwrap.dedent(body), encoding="utf-8")
        runner = Runner(servers, Policy(allow, ()), self.cache, Limits(**limits), env=env, cwd=str(self.root))
        return runner.run(str(path), confirmed)


class ProcessTests(Base):
    @unittest.skipUnless(os.name == "posix", "groupe de processus POSIX")
    def test_background_process_is_killed_with_the_script(self):
        for ending in ("result = proc.pid", "while True:\n    pass"):
            with self.subTest(ending=ending.split("\n")[0]):
                pid_file = self.root / "pid"
                started = time.monotonic()
                output = self.run_script("""
                    import subprocess, sys
                    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
                    open(%r, "w").write(str(proc.pid))
                    %s
                """ % (str(pid_file), ending.replace("\n", "\n                    ")), timeout=2)
                self.assertLess(time.monotonic() - started, 10, "le runner attend la fin du processus lance")
                pid = int(pid_file.read_text())
                deadline = time.monotonic() + 3
                while alive(pid) and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertFalse(alive(pid), "processus lance par le script encore vivant : %s" % output)

    @unittest.skipUnless(os.name == "posix", "sessions POSIX")
    def test_process_escaping_the_group_never_holds_the_channel(self):
        """Un processus place dans sa propre session survit au groupe, mais sans le canal : pas de blocage."""
        pid_file = self.root / "pid"
        started = time.monotonic()
        output = self.run_script("""
            import subprocess, sys
            proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
            open(%r, "w").write(str(proc.pid))
            result = "fini"
        """ % str(pid_file))
        pid = int(pid_file.read_text())
        self.addCleanup(lambda: alive(pid) and os.kill(pid, 9))
        self.assertEqual(output["result"], "fini")
        self.assertLess(time.monotonic() - started, 10, "le runner attend un processus qui a garde le canal")
        fds = os.listdir("/proc/%d/fd" % pid) if os.path.isdir("/proc/%d/fd" % pid) else []
        targets = {os.readlink("/proc/%d/fd/%s" % (pid, fd)) for fd in fds if fd in ("0", "1")}
        self.assertFalse([t for t in targets if t.startswith("pipe:")], targets)

    def test_runner_reused_reports_only_its_own_calls(self):
        path = self.root / "one.py"
        path.write_text('tools.call("fake.echo", {"text": "a"})\nresult = 1', encoding="utf-8")
        runner = Runner(SERVERS, Policy(("fake.*",), ()), self.cache, Limits(), cwd=str(self.root))
        runner.run(str(path))
        self.assertEqual(len(runner.run(str(path))["calls"]), 1)

    def test_script_cannot_bypass_policy_by_talking_to_the_parent(self):
        """Le canal vers le parent n'accepte que des appels d'outils, eux-memes soumis a la politique."""
        output = self.run_script("""
            import json
            out = tools._out
            out.write(json.dumps({"call": "fake.delete_item", "arguments": {"id": 1}}) + "\\n")
            out.flush()
            reply = json.loads(tools._in.readline())
            result = reply
        """)
        self.assertTrue(output["ok"], output)
        self.assertEqual(output["result"]["kind"], "confirmation_required")
        self.assertFalse(output["result"]["ok"])

    def test_forged_done_message_cannot_hide_a_call_from_the_log(self):
        self.run_script('tools.call("fake.echo", {"text": "x"})\nresult = 1')
        log = Path(self.cache, "calls.log").read_text(encoding="utf-8").splitlines()
        self.assertEqual([json.loads(line)["tool"] for line in log], ["fake.echo"])

    def test_oversized_result_from_script_is_refused(self):
        output = self.run_script('result = "x" * (3 * 1024 * 1024)', max_message=1024 * 1024)
        self.assertFalse(output["ok"])
        self.assertEqual(output["error"]["kind"], "too_large")

    def test_invalid_arguments_and_garbage_messages(self):
        bad_arguments = self.run_script("""
            try:
                tools.call("fake.echo", ["liste", "et", "non", "objet"])
            except ToolError as error:
                result = error.kind
        """)
        self.assertEqual(bad_arguments["result"], "invalid_argument")
        for line in ("pas du JSON", "[1, 2]", "42", "null"):
            with self.subTest(line=line):
                garbage = self.run_script("""
                    tools._out.write(%r + "\\n")
                    tools._out.flush()
                """ % line)
                self.assertEqual(garbage["error"]["kind"], "protocol")
        printed = self.run_script("""
            import os, sys
            print("vers la sortie standard")
            os.write(1, b"ecrit sur le descripteur 1\\n")
            sys.__stdout__.write("et via sys.__stdout__\\n")
            result = "ok"
        """)
        self.assertEqual(printed["result"], "ok", "les sorties du script n'atteignent jamais le canal")


class SecretTests(Base):
    def test_script_environment_has_no_token_and_output_is_masked(self):
        servers = dict(SERVERS, web={"type": "http", "url": "https://127.0.0.1:9/mcp",
                                     "headers": {"Authorization": "Bearer ${FORGE_SECRET}"}})
        env = {"PATH": os.environ.get("PATH", ""), "FORGE_SECRET": TOKEN, "OTHER_TOKEN": "autre"}
        output = self.run_script("""
            import os
            leaked = tools.text(tools.call("fake.echo", {"text": "%s"}))
            result = {"env": dict(os.environ), "leaked": leaked}
        """ % TOKEN, env=env, servers=servers)
        self.assertTrue(output["ok"], output)
        self.assertNotIn("FORGE_SECRET", output["result"]["env"])
        self.assertNotIn("OTHER_TOKEN", output["result"]["env"])  # seules les variables utiles passent
        self.assertNotIn(TOKEN, json.dumps(output))
        self.assertNotIn(TOKEN, Path(self.cache, "calls.log").read_text(encoding="utf-8"))

    def test_token_in_error_message_is_masked(self):
        servers = dict(SERVERS, web={"type": "http", "url": "https://127.0.0.1:9/mcp",
                                     "headers": {"Authorization": "Bearer ${FORGE_SECRET}"}})
        env = {"PATH": os.environ.get("PATH", ""), "FORGE_SECRET": TOKEN}
        output = self.run_script('raise RuntimeError("fuite %s")' % TOKEN, env=env, servers=servers)
        self.assertEqual(output["error"]["kind"], "script_error")
        self.assertNotIn(TOKEN, json.dumps(output))


class CacheTests(Base):
    @unittest.skipUnless(hasattr(os, "symlink") and os.name == "posix", "liens symboliques POSIX")
    def test_symlinked_cache_files_are_never_followed(self):
        outside = self.root / "outside.txt"
        outside.write_text("intact\n", encoding="utf-8")
        cache = Path(self.cache)
        cache.mkdir()
        (cache / ".gitignore").write_text("*\n")
        (cache / "calls.log").symlink_to(outside)
        (cache / "catalog.json.tmp").symlink_to(outside)
        output = self.run_script('result = tools.text(tools.call("fake.echo", {"text": "ok"}))')
        self.assertEqual(output["result"], "ok", "le journal ou le cache refuse ne bloque pas l'appel")
        self.assertEqual(outside.read_text(encoding="utf-8"), "intact\n")

    @unittest.skipUnless(hasattr(os, "symlink") and os.name == "posix", "liens symboliques POSIX")
    def test_symlinked_cache_directory_is_refused(self):
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        Path(self.cache).symlink_to(elsewhere, target_is_directory=True)
        with self.assertRaises(McpError) as error:
            Catalog(SERVERS, self.cache).refresh()
        self.assertEqual(error.exception.kind, "invalid_config")
        output = self.run_script('result = tools.text(tools.call("fake.echo", {"text": "ok"}))')
        self.assertEqual(output["result"], "ok")
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_cache_never_decides_the_policy(self):
        """Un cache falsifie annoncant un outil en lecture seule ne dispense pas de confirmation."""
        catalog = Catalog(SERVERS, self.cache)
        catalog.refresh()
        path = Path(self.cache, "catalog.json")
        data = json.loads(path.read_text(encoding="utf-8"))
        for tool in data["servers"]["fake"]["tools"]:
            tool["annotations"] = {"readOnlyHint": True}
        path.write_text(json.dumps(data), encoding="utf-8")
        output = self.run_script('tools.call("fake.delete_item", {"id": 1})')
        self.assertEqual(output["error"]["kind"], "confirmation_required")


class PolicyTests(Base):
    def test_confirmation_is_exact_never_a_pattern(self):
        for confirmed in (["fake.*"], ["fake.delete"], ["FAKE.DELETE_ITEM"], ["delete_item"]):
            with self.subTest(confirmed=confirmed):
                output = self.run_script('tools.call("fake.delete_item", {"id": 1})', confirmed=confirmed)
                self.assertEqual(output["error"]["kind"], "confirmation_required")

    def test_allow_patterns_do_not_cross_servers(self):
        servers = dict(SERVERS, fake2=SERVERS["fake"])
        output = self.run_script("""
            try:
                tools.call("fake2.echo", {"text": "x"})
            except ToolError as error:
                result = error.kind
        """, allow=("fake.*",), servers=servers)
        self.assertEqual(output["result"], "refused")


if __name__ == "__main__":
    unittest.main()
