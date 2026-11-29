"""Serveur web local uniquement, sans dependance externe."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from generator import generate, validate
from forge import web
import argparse
import hmac
import json
import os
import re
import sys

ROOT = Path(__file__).parent
STATIC = {
    "/favicon.svg": (ROOT / "assets" / "favicon.svg", "image/svg+xml"),
    # E18 : bascule. `/` sert le parcours v2 ; l'interface precedente reste sur `/v1` pendant la transition.
    "/": (ROOT / "ui" / "v2" / "journey.html", "text/html; charset=utf-8"),
    "/v1": (ROOT / "ui" / "index.html", "text/html; charset=utf-8"),
    "/legacy": (ROOT / "ui" / "legacy.html", "text/html; charset=utf-8"),
    "/css/app.css": (ROOT / "ui" / "css" / "app.css", "text/css; charset=utf-8"),
    "/js/app.js": (ROOT / "ui" / "js" / "app.js", "text/javascript; charset=utf-8"),
    "/js/legacy.js": (ROOT / "ui" / "js" / "legacy.js", "text/javascript; charset=utf-8"),
    # E16 : route historique du parcours v2, conservee pour les favoris ; tokens du design system E14.
    "/v2/parcours": (ROOT / "ui" / "v2" / "journey.html", "text/html; charset=utf-8"),
    "/v2/journey.css": (ROOT / "ui" / "v2" / "journey.css", "text/css; charset=utf-8"),
    "/v2/journey.js": (ROOT / "ui" / "v2" / "journey.js", "text/javascript; charset=utf-8"),
    # E17a : editeur, panneau diagnostics et flux securises (composants separes, integres en E17 a la coque E15).
    # E15 : coque (themes, densite, panneaux, onglets, palette).
    "/v2/shell.js": (ROOT / "ui" / "v2" / "shell.js", "text/javascript; charset=utf-8"),
    "/v2/shell.css": (ROOT / "ui" / "v2" / "shell.css", "text/css; charset=utf-8"),
    # E17 : onglets des fichiers ouverts de l'editeur.
    "/v2/filetabs.js": (ROOT / "ui" / "v2" / "filetabs.js", "text/javascript; charset=utf-8"),
    "/v2/editor.js": (ROOT / "ui" / "v2" / "editor.js", "text/javascript; charset=utf-8"),
    "/v2/diagnostics.js": (ROOT / "ui" / "v2" / "diagnostics.js", "text/javascript; charset=utf-8"),
    "/v2/workflow.js": (ROOT / "ui" / "v2" / "workflow.js", "text/javascript; charset=utf-8"),
    "/v2/answers.js": (ROOT / "ui" / "v2" / "answers.js", "text/javascript; charset=utf-8"),
    "/v2/skills.js": (ROOT / "ui" / "v2" / "skills.js", "text/javascript; charset=utf-8"),
    "/v2/protection.js": (ROOT / "ui" / "v2" / "protection.js", "text/javascript; charset=utf-8"),
    "/v2/tokens.css": (ROOT / "docs" / "design-system" / "tokens.css", "text/css; charset=utf-8"),
}
# LT01-02 : contrat de l'API locale, incremente a toute modification incompatible d'un endpoint ou d'un format.
CONTRACT_VERSION = 1
# Jeton de session facultatif (extension VS Code) : s'il est defini, toute requete locale qui lit des donnees
# personnelles ou modifie un etat doit porter `X-Forge-Token` identique. Non defini : comportement inchange.
TOKEN_ENV = "FORGE_SESSION_TOKEN"
TOKEN_HEADER = "X-Forge-Token"
TOKEN_MIN_LENGTH = 32
LOCAL_HOST = re.compile(r"^(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?$")
LOCAL_ORIGIN = re.compile(r"^http://(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?$")
LEGACY_LIMIT = 16384
API_LIMIT = 65536
FILES_API_LIMIT = 2500000
WRITE_API_LIMIT = 6000000  # fichiers edites (2 Mio) + contenus fusionnes, echappement JSON compris
API_POST = {
    "/api/plan": (web.plan_payload, API_LIMIT),
    "/api/archive": (web.archive_payload, FILES_API_LIMIT),
    "/api/files/validate": (web.preview_validate_payload, FILES_API_LIMIT),
    "/api/answers/validate": (web.answers_validate_payload, API_LIMIT),
    "/api/profiles": (web.profile_create_payload, API_LIMIT),
    "/api/skills/search": (web.skills_search_payload, API_LIMIT),
    "/api/skills/verify": (web.skills_verify_payload, API_LIMIT),
    "/api/github/protection/prepare": (web.branch_protection_payload, API_LIMIT),
    "/api/destination/browse": (web.destination_browse_payload, API_LIMIT),
    "/api/write/compare": (web.write_compare_payload, FILES_API_LIMIT),
    "/api/write/apply": (web.write_apply_payload, WRITE_API_LIMIT),
}
PROFILE_PATH = re.compile(r"^/api/profiles/([a-z0-9][a-z0-9-]{0,47})$")


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, content, media="text/plain; charset=utf-8", download=None):
        self.send_response(code)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; style-src 'self'; script-src 'self'; connect-src 'self'")
        if download:
            self.send_header("Content-Disposition", 'attachment; filename="' + download + '"')
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        if self.path == "/api/catalog":
            return self.reply(*web.catalog_payload())
        if self.path == "/api/version":  # sans donnee : permet a un client de verifier le contrat avant tout appel
            return self.reply(200, json.dumps({"ok": True, "contract": CONTRACT_VERSION}).encode("utf-8"),
                              "application/json; charset=utf-8")
        if self.path == "/api/profiles":  # donnees locales : controle Host contre le rebinding DNS
            return self.safe_reply(web.profiles_payload) if self.local_request() else None
        resource = STATIC.get(self.path)
        if resource is None:
            return self.reply(404, b"Not found")
        path, media = resource
        self.reply(200, path.read_bytes(), media)

    def safe_reply(self, handler, *args):
        """Execute un cas d'usage ; une erreur imprevue donne un 500 sans detail."""
        try:
            response = handler(*args)
        except Exception:  # erreur imprevue : journal local, reponse sans detail
            self.log_error("Erreur interne sur %s", self.path)
            return self.reply(500, b"Erreur interne")
        return self.reply(*response)

    def local_request(self):
        """Hote et origine loopback obligatoires pour toute modification."""
        if not LOCAL_HOST.fullmatch(self.headers.get("Host", "")):
            self.reply(403, b"Hote interdit")
            return False
        origin = self.headers.get("Origin")
        if origin is not None and not LOCAL_ORIGIN.fullmatch(origin):
            self.reply(403, b"Origine interdite")
            return False
        token = session_token()
        if token is not None and not hmac.compare_digest(self.headers.get(TOKEN_HEADER, "").encode("utf-8"),
                                                         token.encode("utf-8")):
            self.reply(403, b"Jeton de session requis")
            return False
        return True

    def read_json_body(self, limit):
        """Controles communs : requete locale, JSON, taille bornee. Retourne le corps ou None."""
        if not self.local_request():
            return None
        if self.headers.get_content_type() != "application/json":
            self.reply(415, b"Content-Type application/json requis")
            return None
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 0 < size <= limit:
            self.reply(400, b"Taille de requete invalide")
            return None
        return self.rfile.read(size)

    def do_POST(self):
        if self.path in API_POST:
            handler, limit = API_POST[self.path]
            raw = self.read_json_body(limit)
            return None if raw is None else self.safe_reply(handler, raw)
        if self.path != "/generate":
            return self.reply(404, b"Not found")
        raw = self.read_json_body(LEGACY_LIMIT)
        if raw is None:
            return None
        try:
            config = validate(json.loads(raw))
            result = generate(config)
        except (ValueError, TypeError, UnicodeError, json.JSONDecodeError) as exc:
            return self.reply(400, str(exc).encode("utf-8"))
        self.reply(200, result, "application/zip", config["name"] + ".zip")

    def do_PUT(self):
        match = PROFILE_PATH.fullmatch(self.path)
        if not match:
            return self.reply(404, b"Not found")
        raw = self.read_json_body(API_LIMIT)
        return None if raw is None else self.safe_reply(web.profile_update_payload, match.group(1), raw)

    def do_DELETE(self):
        match = PROFILE_PATH.fullmatch(self.path)
        if not match:
            return self.reply(404, b"Not found")
        if self.local_request():
            self.safe_reply(web.profile_delete_payload, match.group(1))


def session_token():
    """Jeton de session de l'environnement, ou None s'il n'est pas defini."""
    token = os.environ.get(TOKEN_ENV)
    return token if token else None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Serveur local de Forge-my-Project (127.0.0.1 uniquement).")
    parser.add_argument("--port", type=int, default=8765, help="port d'ecoute (defaut 8765, 0 = port libre choisi par le systeme)")
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("--port doit etre entre 0 et 65535")
    token = session_token()
    if token is not None and len(token) < TOKEN_MIN_LENGTH:
        parser.error("%s doit contenir au moins %d caracteres" % (TOKEN_ENV, TOKEN_MIN_LENGTH))
    httpd = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    # Premiere ligne de sortie : adresse reelle (port choisi compris), lue par les clients qui lancent le serveur.
    print("http://127.0.0.1:%d" % httpd.server_address[1], flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
