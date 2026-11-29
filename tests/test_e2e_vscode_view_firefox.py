"""Vue laterale de l'extension VS Code (LT01-04) dans Firefox reel : la vraie page (`vscode/media`), une API
VS Code simulee (`acquireVsCodeApi`) et une passerelle de test qui applique les routes de `vscode/src/bridge.js`
au moteur reel (`forge.web`), sans reseau. Verifie rendu, prerequis, profils, apercu, diagnostics et etat.
La recette dans VS Code reel reste LT01-07.

Actif avec FORGE_E2E=1, geckodriver et firefox.
"""
import json
import os
import re
import threading
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from forge import web
from tests import test_e2e_firefox as base
from tests import test_e2e_acceptance_firefox as acceptance

ENABLED = base.ENABLED
ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "vscode" / "media"
BRIDGE = (ROOT / "vscode" / "src" / "bridge.js").read_text(encoding="utf-8")
ROUTES = {name: path for name, path in re.findall(r"(\w+): \{method: '(?:GET|POST)', path: '([^']+)'", BRIDGE)}

# Page de la vue integree avec un hote simule : messages -> passerelle de test (meme origine), etat en memoire.
PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Forge</title>
<link rel="stylesheet" href="/media/panel.css"><script src="/stub.js"></script></head>
<body><main id="forge"><p id="status" role="status">Chargement du catalogue…</p></main>
<script src="/media/model.js"></script><script src="/media/panel.js"></script></body></html>"""
STUB = """
window.__state = JSON.parse(sessionStorage.getItem('state') || 'null');
window.__messages = [];
window.acquireVsCodeApi = () => ({
  getState: () => window.__state,
  setState: state => { window.__state = state; sessionStorage.setItem('state', JSON.stringify(state)); },
  postMessage: message => {
    if (message.type === 'show' || message.type === 'diff') {  // apercu et diff : traites par l'extension
      window.__messages.push(message.type + ':' + message.path + ':' + typeof message.content);
      return;
    }
    if (message.type === 'copy') { window.__messages.push('copy:' + message.text); return; }
    window.__messages.push(message.route);
    fetch('/bridge', {method: 'POST', body: JSON.stringify(message)}).then(r => r.json())
      .then(reply => window.dispatchEvent(new MessageEvent('message', {data: reply})));
  },
});
"""


class BridgeHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, body, media):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass  # page rechargee pendant la reponse : sans effet sur le test

    def do_GET(self):
        if self.path == "/view":
            return self.send(200, PAGE, "text/html; charset=utf-8")
        if self.path == "/stub.js":
            return self.send(200, STUB, "text/javascript")
        name = self.path.removeprefix("/media/")
        target = MEDIA / name
        if self.path.startswith("/media/") and target.parent == MEDIA and target.is_file():
            media = "text/css" if name.endswith(".css") else "text/javascript"
            return self.send(200, target.read_bytes(), media)
        return self.send(404, "absent", "text/plain")

    def do_POST(self):
        message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        reply = {"type": "reply", "id": message["id"]}
        path = ROUTES.get(message.get("route"))
        body = dict(message.get("body") or {})
        if path is None:
            reply.update(ok=False, error="Action non autorisée")
        elif path in ("/api/write/compare", "/api/write/apply") and "destination" in body:
            reply.update(ok=False, error="Destination refusée")  # comme bridge.js
        else:
            if path in ("/api/write/compare", "/api/write/apply"):
                # Destination fixee comme par l'extension ; la confirmation modale (bridge.js) est testee avec Node.
                body["destination"] = os.path.join(os.environ["FORGE_WRITE_ROOT"], "vue-ecriture")
            raw = json.dumps(body).encode("utf-8")
            call = {"/api/catalog": lambda: web.catalog_payload(), "/api/plan": lambda: web.plan_payload(raw),
                    "/api/profiles": lambda: web.profiles_payload(),
                    "/api/answers/validate": lambda: web.answers_validate_payload(raw),
                    "/api/files/validate": lambda: web.preview_validate_payload(raw),
                    "/api/write/compare": lambda: web.write_compare_payload(raw),
                    "/api/write/apply": lambda: web.write_apply_payload(raw),
                    "/api/skills/search": lambda: web.skills_search_payload(raw),
                    "/api/skills/verify": lambda: web.skills_verify_payload(raw),
                    "/api/github/protection/prepare": lambda: web.branch_protection_payload(raw)}[path]
            status, payload = call()[:2]
            reply.update(ok=True, status=status, body=json.loads(payload))
        self.send(200, json.dumps(reply), "application/json")


@unittest.skipUnless(ENABLED, "FORGE_E2E=1, geckodriver et firefox requis")
class FirefoxVscodeViewTests(acceptance.Common, unittest.TestCase):
    call = classmethod(base.FirefoxFormTests.call.__func__)

    @classmethod
    def setUpClass(cls):
        base.FirefoxFormTests.setUpClass.__func__(cls)
        cls.bridge = ThreadingHTTPServer(("127.0.0.1", 0), BridgeHandler)
        threading.Thread(target=cls.bridge.serve_forever, daemon=True).start()
        cls.view = "http://127.0.0.1:%d/view" % cls.bridge.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.bridge.shutdown()
        cls.bridge.server_close()
        base.FirefoxFormTests.tearDownClass.__func__(cls)

    def setUp(self):
        self.cmd("POST", "/window/rect", {"width": 420, "height": 900})  # largeur d'une vue laterale
        self.cmd("POST", "/url", {"url": self.view})
        self.js("sessionStorage.clear()")
        self.open_view()

    def open_view(self):
        self.cmd("POST", "/url", {"url": self.view})
        self.js(acceptance.ERROR_CAPTURE)
        self.wait("return document.querySelector('#name') !== null")

    def state(self):
        return self.js("return document.querySelector('#validation').dataset.state")

    def test_questionnaire_preview_diagnostics_and_restored_state(self):
        self.assertIn("À compléter", self.js("return document.querySelector('#validation').textContent"))
        self.assertIsNone(self.js("return document.querySelector('#tech-pytest')"))  # prerequis absent
        self.js("const n = document.querySelector('#name'); n.value = 'demo-vue'; n.dispatchEvent(new Event('input'));")
        self.click("#type-cli")
        self.click("#tech-python")
        self.wait("return document.querySelector('#tech-pytest') !== null")  # propose apres python
        self.click("#tech-pytest")
        self.click("#agent-claude")
        self.wait("return document.querySelector('#validation').dataset.state === 'valid'")
        self.assertRegex(self.js("return document.querySelector('#files-summary').textContent"), r"Fichiers prévus \(\d+\)")
        self.assertIn("pyproject.toml", self.js("return document.querySelector('#files').textContent"))
        self.assertIn("Description vide", self.js("return document.querySelector('#diagnostics').textContent"))
        # Decocher python retire pytest (prerequis) et le signale.
        self.click("#tech-python")
        self.assertIsNone(self.js("return document.querySelector('#tech-pytest')"))
        self.assertIn("Retiré", self.js("return document.querySelector('#notice').textContent"))
        self.click("#tech-python")
        self.wait("return document.querySelector('#validation').dataset.state === 'valid'")
        # Etat de la vue restaure apres rechargement.
        self.open_view()
        self.assertEqual(self.js("return document.querySelector('#name').value"), "demo-vue")
        self.assertTrue(self.js("return document.querySelector('#tech-python').checked"))
        self.wait("return document.querySelector('#validation').dataset.state === 'valid'")
        self.assertEqual(set(self.js("return window.__messages")), {"catalog", "profiles", "plan"})  # lecture seule sans action
        self.assert_no_errors()

    def test_profile_loading_keeps_the_name(self):
        self.js("const n = document.querySelector('#name'); n.value = 'profil-vue'; n.dispatchEvent(new Event('input'));")
        self.wait("return document.querySelectorAll('#profile option').length > 1")
        self.js("const s = document.querySelector('#profile'); s.value = 'typescript-web-react';"
                " s.dispatchEvent(new Event('change'));")
        self.assertTrue(self.js("return document.querySelector('#tech-react').checked"))
        self.assertEqual(self.js("return document.querySelector('#name').value"), "profil-vue")
        self.assertIn("chargé", self.js("return document.querySelector('#notice').textContent"))
        self.wait("return ['valid', 'invalid'].includes(document.querySelector('#validation').dataset.state)")
        self.assert_no_errors()

    def fill(self, name):
        self.js("const n = document.querySelector('#name'); n.value = arguments[0]; n.dispatchEvent(new Event('input'));", name)
        self.click("#type-cli")
        self.click("#tech-python")
        self.click("#agent-claude")
        self.wait("return document.querySelector('#validation').dataset.state === 'valid'")

    def test_compare_decide_and_write_into_the_workspace(self):
        self.fill("vue-ecriture")
        self.assertTrue(self.js("return document.querySelector('#write-apply').disabled"))  # jamais avant comparaison
        self.js("document.querySelector('#files-box').open = true")
        if self.js("return document.querySelector('#ack') !== null"):
            self.click("#ack")
        self.click("#write-compare")
        self.wait("return document.querySelector('#write-status').textContent.includes('Aucune écriture effectuée')")
        self.assertIn("Nouveau dossier", self.js("return document.querySelector('#write-status').textContent"))
        self.assertFalse(self.js("return document.querySelector('#write-apply').disabled"))
        self.click("#write-apply")
        self.wait("return document.querySelector('#write-status').textContent.includes('Écriture terminée')")
        target = os.path.join(os.environ["FORGE_WRITE_ROOT"], "vue-ecriture", "README.md")
        self.assertTrue(os.path.isfile(target))
        self.assertGreater(self.js("return document.querySelectorAll('#write-report li').length"), 5)
        # Conflit : fichier modifie localement, decision obligatoire avant l'ecriture, « conserver » respecte.
        with open(target, "w", encoding="utf-8") as handle:
            handle.write("# Version locale\n")
        if self.js("return document.querySelector('#ack') !== null && !document.querySelector('#ack').checked"):
            self.click("#ack")
        self.click("#write-compare")
        self.wait("return document.querySelector('[data-entry=\"README.md\"]') !== null")
        self.assertEqual(self.js("return document.querySelector('[data-entry=\"README.md\"]').dataset.status"), "conflict")
        self.assertTrue(self.js("return document.querySelector('#write-apply').disabled"))  # conflit sans decision
        self.click('[data-entry="README.md"] input[value="keep"]')
        self.click("#write-apply")
        self.wait("return document.querySelector('#write-status').textContent.includes('Écriture terminée')")
        with open(target, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "# Version locale\n")
        # Toute modification de la configuration invalide la comparaison.
        self.click("#write-compare")
        self.wait("return document.querySelector('#write-status').textContent.includes('Aucune écriture effectuée')")
        self.js("const d = document.querySelector('#description'); d.value = 'changement'; d.dispatchEvent(new Event('input'));")
        self.assertTrue(self.js("return document.querySelector('#write-apply').disabled"))
        self.assertEqual(self.js("return document.querySelectorAll('#entries li').length"), 0)
        self.assert_no_errors()

    def test_file_preview_and_diff_requests_go_to_the_extension(self):
        self.fill("vue-apercu")
        self.js("document.querySelector('#files-box').open = true")
        self.click('#files [data-path="README.md"]')
        self.wait("return window.__messages.includes('show:README.md:string')")  # contenu prevu joint
        self.assert_no_errors()

    def open_with_answers(self, answers):
        self.js("sessionStorage.setItem('state', JSON.stringify({answers: arguments[0]}))", answers)
        self.open_view()

    def test_skills_search_approval_verification_and_online_check(self):
        type(self).skill_client = base.FakeGh()
        self.open_with_answers({"name": "shop-web", "project_type": "web", "agents": ["claude"],
                                "technologies": ["node", "typescript", "react", "vitest"]})
        self.wait("return document.querySelector('#validation').dataset.state === 'valid'")
        self.click("#skills-search")
        self.wait("return document.querySelectorAll('#skills-candidates [data-skill]').length === 2")
        card = self.js("return document.querySelector('[data-skill=\"webapp-testing\"]').textContent")
        for expected in ("source reconnue", "anthropics/skills/skills", "run.py"):
            self.assertIn(expected, card)
        self.assertTrue(self.js("return document.querySelector('[data-skill=\"webapp-testing\"] a').href.startsWith('https://github.com/')"))
        # Source non reconnue : approbation possible seulement apres la case d'examen.
        self.assertTrue(self.js("return document.querySelector('[data-skill=\"react-helper\"] [data-action=\"approve\"]').disabled"))
        self.click('[data-skill="react-helper"] input[type="checkbox"]')
        self.assertFalse(self.js("return document.querySelector('[data-skill=\"react-helper\"] [data-action=\"approve\"]').disabled"))
        self.click('[data-skill="react-helper"] [data-action="refuse"]')
        self.click('[data-skill="webapp-testing"] [data-action="approve"]')
        self.assertEqual([s["name"] for s in self.js("return window.__state.answers.external_skills")], ["webapp-testing"])
        self.click("#skills-verify")
        self.wait("return document.querySelector('#skills-approved [data-status]').dataset.status === 'PASS'")
        # Verification en ligne avec les skills : options appliquees au plan, retirees a la premiere modification.
        self.wait("return document.querySelector('#validation').dataset.state === 'valid'")
        self.assertTrue(self.js("return document.querySelector('#online-run').disabled"))  # aucune option cochee
        self.click("#net-skills")
        self.click("#online-run")
        self.wait("return document.querySelector('#online-mode').textContent.includes('vérifié en ligne (skills)')")
        self.assertEqual(self.state(), "valid")
        self.js("const d = document.querySelector('#description'); d.value = 'modifiee'; d.dispatchEvent(new Event('input'));")
        self.wait("return document.querySelector('#online-mode').textContent.includes('hors ligne')")
        self.assert_no_errors()

    def test_branch_protection_command_is_prepared_and_copied_never_run(self):
        proposal = {"repository": "owner/project", "branch": "main", "head_sha": "a" * 40, "available_checks": ["python"],
                    "required_checks": ["python"], "permissions": {"admin": True}, "required_permission": "Administration: write",
                    "can_apply": True, "protection_verified": True, "protection_active": False, "warnings": ["Controle lint non propose."],
                    "command": "gh api --method PUT repos/owner/project/branches/main/protection --input -", "manual_only": True}
        with mock.patch("forge.web.prepare_branch_protection", return_value=proposal) as prepared:
            self.js("document.querySelector('#protection-box').open = true")
            self.js("const r = document.querySelector('#gh-repository'); r.value = 'owner/project';")
            self.click("#gh-prepare")
            self.wait("return document.querySelector('#gh-command').value !== ''")
        prepared.assert_called_once_with("owner/project", "main")
        self.assertIn("Controle lint non propose.", self.js("return document.querySelector('#gh-summary').textContent"))
        self.assertTrue(self.js("return document.querySelector('#gh-command').readOnly"))
        self.click("#gh-copy")
        self.assertIn("copy:" + proposal["command"], self.js("return window.__messages"))
        with mock.patch("forge.web.prepare_branch_protection", side_effect=ValueError("GitHub CLI absente")):
            self.click("#gh-prepare")
            self.wait("return document.querySelector('#gh-status').textContent.includes('GitHub CLI absente')")
        self.assertEqual(self.js("return document.querySelector('#gh-command').value"), "")
        self.assert_no_errors()

    def test_every_control_has_a_label(self):
        unnamed = self.js("return [...document.querySelectorAll('input, select, textarea')].filter(n =>"
                          " !(n.labels && n.labels.length) && !n.getAttribute('aria-label')).map(n => n.id)")
        self.assertEqual(unnamed, [])


for _name in ("cmd", "find", "js", "click", "wait"):
    setattr(FirefoxVscodeViewTests, _name, getattr(base.FirefoxFormTests, _name))
del _name

if __name__ == "__main__":
    unittest.main()
