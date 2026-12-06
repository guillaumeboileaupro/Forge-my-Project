"""Serveur MCP simule, deterministe et sans dependance (issue #75, CE-02).

Utilise par les tests du client et, plus tard, par le benchmark hors ligne.
- stdio : `python fake_mcp_server.py stdio [--noise] [--ping] [--crash-on NAME]`
- HTTP  : `serve_http(...)` dans le processus de test (thread), JSON ou SSE.

Outils : echo, list_items (gros resultat), slow, fail (isError), delete_item
(annonce destructiveHint) ; pagination de tools/list par pages de 2.
"""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = 2
TOOLS = [
    {"name": "echo", "description": "Renvoie le texte recu.",
     "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
     "annotations": {"readOnlyHint": True}},
    {"name": "list_items", "description": "Liste des elements numerotes (gros resultat).",
     "inputSchema": {"type": "object", "properties": {"count": {"type": "integer"}}},
     "annotations": {"readOnlyHint": True}},
    {"name": "slow", "description": "Attend avant de repondre.",
     "inputSchema": {"type": "object", "properties": {"seconds": {"type": "number"}}},
     "annotations": {"readOnlyHint": True}},
    {"name": "fail", "description": "Echoue toujours (erreur d'outil).",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "delete_item", "description": "Supprime un element.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]},
     "annotations": {"destructiveHint": True}},
]


def synthetic_tools(count):
    """Outils supplementaires deterministes (taille realiste de schema) pour le benchmark CE-07."""
    tools = []
    for index in range(count):
        tools.append({
            "name": "resource_%02d_get" % index,
            "description": "Lit la ressource %02d du projet : filtres par etat, auteur, etiquette et date ; "
                           "pagination par curseur." % index,
            "inputSchema": {"type": "object", "properties": {
                "state": {"type": "string", "enum": ["open", "closed", "all"], "description": "Etat recherche."},
                "author": {"type": "string", "description": "Identifiant de l'auteur."},
                "labels": {"type": "array", "items": {"type": "string"}, "description": "Etiquettes exigees."},
                "since": {"type": "string", "format": "date-time", "description": "Date minimale (ISO 8601)."},
                "cursor": {"type": "string", "description": "Curseur de la page suivante."},
                "per_page": {"type": "integer", "minimum": 1, "maximum": 100, "description": "Taille de page."}}},
            "annotations": {"readOnlyHint": True}})
    return tools


def call(name, args):
    if name == "echo":
        if not isinstance(args.get("text"), str):
            return None, {"code": -32602, "message": "argument text requis"}
        return {"content": [{"type": "text", "text": args["text"]}]}, None
    if name == "list_items":
        items = [{"id": i, "name": "element-%d" % i, "tags": ["a", "b"]} for i in range(int(args.get("count", 100)))]
        return {"content": [{"type": "text", "text": json.dumps(items)}], "structuredContent": {"items": items}}, None
    if name == "slow":
        time.sleep(float(args.get("seconds", 1)))
        return {"content": [{"type": "text", "text": "fini"}]}, None
    if name == "fail":
        return {"content": [{"type": "text", "text": "echec simule"}], "isError": True}, None
    if name == "delete_item":
        return {"content": [{"type": "text", "text": "supprime %s" % args.get("id")}]}, None
    return None, {"code": -32602, "message": "outil inconnu : %s" % name}


def handle(message, tools=None):
    """Reponse JSON-RPC a un message client, ou None pour une notification."""
    tools = TOOLS if tools is None else tools
    method, ident = message.get("method"), message.get("id")
    if ident is None:
        return None
    params = message.get("params") or {}
    result, error = None, None
    if method == "initialize":
        result = {"protocolVersion": params.get("protocolVersion"), "capabilities": {"tools": {}},
                  "serverInfo": {"name": "fake-mcp", "version": "1.0.0"}}
    elif method == "tools/list":
        start = int(params.get("cursor") or 0)
        result = {"tools": tools[start:start + PAGE]}
        if start + PAGE < len(tools):
            result["nextCursor"] = str(start + PAGE)
    elif method == "tools/call":
        result, error = call(params.get("name"), params.get("arguments") or {})
    elif method == "ping":
        result = {}
    else:
        error = {"code": -32601, "message": "methode inconnue"}
    reply = {"jsonrpc": "2.0", "id": ident}
    reply.update({"error": error} if error else {"result": result})
    return reply


def run_stdio(argv):
    noise, ping = "--noise" in argv, "--ping" in argv
    crash = argv[argv.index("--crash-on") + 1] if "--crash-on" in argv else None
    tools = TOOLS + synthetic_tools(int(argv[argv.index("--extra") + 1]) if "--extra" in argv else 0)
    out = sys.stdout
    for line in sys.stdin:
        message = json.loads(line)
        if crash and (message.get("params") or {}).get("name") == crash:
            sys.exit(3)
        if noise:
            out.write("journal du serveur, pas du JSON\n")
        if ping and message.get("method") == "tools/call":
            out.write(json.dumps({"jsonrpc": "2.0", "id": "srv-1", "method": "ping"}) + "\n")
            out.flush()
            json.loads(sys.stdin.readline())  # reponse du client au ping
        reply = handle(message, tools)
        if reply is not None:
            out.write(json.dumps(reply) + "\n")
            out.flush()


def serve_http(sse=False, token=None, session="sess-42", redirect=None):
    """Demarre un serveur HTTP local ; renvoie (serveur, url, requetes recues).

    `redirect` : URL vers laquelle toute requete est redirigee (302), pour verifier
    que le client ne suit jamais une redirection avec son jeton."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):  # une redirection 302 suivie deviendrait un GET : il est enregistre
            seen.append({"method": "GET", "auth": self.headers.get("Authorization")})
            self.send_response(405)
            self.end_headers()

        def do_POST(self):
            message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append({"method": message.get("method"), "session": self.headers.get("Mcp-Session-Id"),
                         "version": self.headers.get("MCP-Protocol-Version"),
                         "auth": self.headers.get("Authorization")})
            if redirect:
                self.send_response(302)
                self.send_header("Location", redirect)
                self.end_headers()
                return
            if token and self.headers.get("Authorization") != "Bearer " + token:
                self.send_response(401)
                self.end_headers()
                return
            reply = handle(message)
            if reply is None:
                self.send_response(202)
                self.end_headers()
                return
            if sse:
                body = ("event: message\ndata: %s\n\n" % json.dumps(
                    {"jsonrpc": "2.0", "method": "notifications/progress", "params": {}})
                    + "event: message\ndata: %s\n\n" % json.dumps(reply)).encode()
                kind = "text/event-stream"
            else:
                body, kind = json.dumps(reply).encode(), "application/json"
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            if message.get("method") == "initialize":
                self.send_header("Mcp-Session-Id", session)
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, "http://127.0.0.1:%d/mcp" % server.server_address[1], seen


if __name__ == "__main__":
    run_stdio(sys.argv[1:])
