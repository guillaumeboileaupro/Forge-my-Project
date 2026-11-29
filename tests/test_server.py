import http.client
import io
import json
import os
import subprocess
import sys
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from server import Handler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]


CONFIG = {
    "name": "server-test",
    "description": "Server integration test",
    "language": "python",
    "agent": "codex",
    "deployment": "none",
    "security": "strict",
}


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection(*self.server.server_address, timeout=2)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        result = response.status, dict(response.getheaders()), response.read()
        connection.close()
        return result

    def test_index_and_security_headers(self):
        status, headers, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Forge-my-Project", body)
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")

    def test_static_assets_are_served_with_strict_csp(self):
        for path, media in (("/css/app.css", "text/css"), ("/js/app.js", "text/javascript")):
            with self.subTest(path=path):
                status, headers, body = self.request("GET", path)
                self.assertEqual(status, 200)
                self.assertTrue(headers["Content-Type"].startswith(media))
                self.assertTrue(body)
                self.assertNotIn("'unsafe-inline'", headers["Content-Security-Policy"])

    def test_unknown_route_returns_not_found(self):
        status, _, _ = self.request("GET", "/missing")
        self.assertEqual(status, 404)

    def test_generate_returns_safe_zip(self):
        body = json.dumps(CONFIG)
        status, headers, content = self.request(
            "POST",
            "/generate",
            body,
            {"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/zip")
        self.assertEqual(headers["Content-Disposition"], 'attachment; filename="server-test.zip"')
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            self.assertIn("server-test/AGENTS.md", archive.namelist())

    def test_rejects_non_json_content_type(self):
        status, _, _ = self.request("POST", "/generate", json.dumps(CONFIG))
        self.assertEqual(status, 415)

    def test_rejects_foreign_host(self):
        status, _, _ = self.request(
            "POST",
            "/generate",
            json.dumps(CONFIG),
            {"Content-Type": "application/json", "Host": "attacker.example"},
        )
        self.assertEqual(status, 403)

    def test_rejects_invalid_and_oversized_bodies(self):
        status, _, _ = self.request(
            "POST", "/generate", "{", {"Content-Type": "application/json"}
        )
        self.assertEqual(status, 400)
        status, _, _ = self.request(
            "POST", "/generate", b"x" * 16385, {"Content-Type": "application/json"}
        )
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()


class ContractAndSessionTokenTests(unittest.TestCase):
    """LT01-02 : version du contrat de l'API locale et jeton de session facultatif (extension VS Code)."""
    TOKEN = "t" * 40

    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    request = ServerTests.request

    def post_answers(self, headers=None):
        body = json.dumps({"document": {"format": "forge-my-project/answers", "schema_version": 1, "answers": {}}})
        return self.request("POST", "/api/answers/validate", body, dict({"Content-Type": "application/json"}, **(headers or {})))

    def test_version_exposes_the_contract(self):
        import server
        status, headers, body = self.request("GET", "/api/version")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
        self.assertEqual(json.loads(body), {"ok": True, "contract": server.CONTRACT_VERSION})

    def test_without_token_the_behaviour_is_unchanged(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FORGE_SESSION_TOKEN", None)
            self.assertEqual(self.post_answers()[0], 200)

    def test_token_is_required_for_every_local_request_when_set(self):
        with mock.patch.dict(os.environ, {"FORGE_SESSION_TOKEN": self.TOKEN}):
            for headers in ({}, {"X-Forge-Token": "faux"}, {"X-Forge-Token": self.TOKEN[:-1]}):
                with self.subTest(headers=headers):
                    status, _, body = self.post_answers(headers)
                    self.assertEqual((status, body), (403, b"Jeton de session requis"))
            self.assertEqual(self.post_answers({"X-Forge-Token": self.TOKEN})[0], 200)
            # Donnees personnelles (profils) et suppression : meme exigence.
            self.assertEqual(self.request("GET", "/api/profiles")[0], 403)
            self.assertEqual(self.request("DELETE", "/api/profiles/absent")[0], 403)
            # Contenus publics sans donnee personnelle : inchanges.
            self.assertEqual(self.request("GET", "/api/version")[0], 200)
            self.assertEqual(self.request("GET", "/api/catalog")[0], 200)
            self.assertEqual(self.request("GET", "/")[0], 200)
            # Le jeton ne leve jamais les autres controles (hote).
            status, _, _ = self.post_answers({"X-Forge-Token": self.TOKEN, "Host": "attacker.example"})
            self.assertEqual(status, 403)


class ContractFreezeTests(unittest.TestCase):
    """Contrat 1 de l'API locale fige : toute route ou tout champ de requete modifie doit changer CONTRACT_VERSION
    (et ce test), pour qu'un client (extension VS Code) detecte l'incompatibilite au demarrage."""
    CONTRACT_1 = {
        "post": {"/api/plan", "/api/archive", "/api/files/validate", "/api/answers/validate", "/api/profiles",
                 "/api/skills/search", "/api/skills/verify", "/api/github/protection/prepare",
                 "/api/destination/browse", "/api/write/compare", "/api/write/apply"},
        "request_fields": {"config", "verify", "skills"},
        "profile_fields": {"label", "description", "answers"},
        "token_header": "X-Forge-Token",
    }

    def test_contract_one_is_frozen(self):
        import server
        from forge import web
        from forge.config.profiles import PROFILE_FIELDS
        self.assertEqual(server.CONTRACT_VERSION, 1)
        self.assertEqual(set(server.API_POST), self.CONTRACT_1["post"])
        self.assertEqual(web.REQUEST_FIELDS, self.CONTRACT_1["request_fields"])
        self.assertEqual(set(PROFILE_FIELDS), self.CONTRACT_1["profile_fields"])
        self.assertEqual(server.TOKEN_HEADER, self.CONTRACT_1["token_header"])
        self.assertEqual(server.PROFILE_PATH.pattern, r"^/api/profiles/([a-z0-9][a-z0-9-]{0,47})$")


class ServerEntryPointTests(unittest.TestCase):
    """Lancement par un client (extension) : port libre choisi par le systeme, adresse en premiere ligne."""

    def run_server(self, *args, env=None):
        process = subprocess.Popen([sys.executable, str(ROOT / "server.py"), *args], cwd=ROOT, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, env=dict(os.environ, **(env or {})))
        self.addCleanup(lambda: (process.poll() is None and process.terminate(), process.wait(10)))
        return process

    def test_port_zero_prints_the_real_address_first(self):
        process = self.run_server("--port", "0")
        line = process.stdout.readline().strip()
        self.assertRegex(line, r"^http://127\.0\.0\.1:[1-9][0-9]*$")
        host, port = line.removeprefix("http://").split(":")
        connection = http.client.HTTPConnection(host, int(port), timeout=5)
        connection.request("GET", "/api/version")
        self.assertEqual(json.loads(connection.getresponse().read())["contract"], 1)
        connection.close()

    def test_short_token_refuses_to_start(self):
        process = self.run_server("--port", "0", env={"FORGE_SESSION_TOKEN": "court"})
        self.assertEqual(process.wait(10), 2)
        self.assertIn("FORGE_SESSION_TOKEN", process.stderr.read())
