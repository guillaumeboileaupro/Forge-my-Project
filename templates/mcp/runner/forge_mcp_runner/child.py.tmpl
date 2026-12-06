"""Processus enfant qui execute le script de l'agent (issue #75, CE-04).

Lance par le runner avec `python -I child.py script.py`, sans les variables
d'environnement secretes : seul le runner parent detient les sessions MCP et
les jetons. Le script recoit un objet `tools` et place sa reponse dans la
variable globale `result` (valeur JSON). Ses `print` vont sur la sortie
d'erreur et ne sont pas renvoyes au modele.

Protocole avec le parent (une ligne JSON par message) :
    enfant -> parent : {"call": "serveur.outil", "arguments": {...}}
    parent -> enfant : {"ok": true, "result": {...}} | {"ok": false, "kind": ..., "error": ...}
    enfant -> parent : {"done": true, "result": ...} | {"done": false, "kind": ..., "error": ...}
"""
import json
import os
import runpy
import sys
import traceback


class ToolError(Exception):
    """Appel d'outil refuse ou en echec ; `kind` reprend le motif du runner."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind


class Tools:
    def __init__(self, channel_in, channel_out):
        self._in = channel_in
        self._out = channel_out

    def call(self, qualified, arguments=None):
        """Appelle `serveur.outil` ; renvoie le resultat MCP (`content`, `structuredContent`)."""
        self._out.write(json.dumps({"call": qualified, "arguments": arguments or {}}) + "\n")
        self._out.flush()
        line = self._in.readline()
        if not line:
            raise SystemExit(70)
        reply = json.loads(line)
        if not reply.get("ok"):
            raise ToolError(reply.get("kind", "error"), reply.get("error", "erreur"))
        return reply["result"]

    @staticmethod
    def text(result):
        """Concatene les blocs texte d'un resultat MCP."""
        return "\n".join(block.get("text", "") for block in result.get("content", [])
                         if isinstance(block, dict) and block.get("type") == "text")

    def json(self, result):
        """Contenu structure du resultat, sinon son texte decode en JSON."""
        if isinstance(result.get("structuredContent"), dict):
            return result["structuredContent"]
        return json.loads(self.text(result))


def main(path):
    channel_in = sys.stdin
    channel_out = sys.stdout
    sys.stdout = sys.stderr
    sys.stdin = open(os.devnull)
    scope = {"tools": Tools(channel_in, channel_out), "ToolError": ToolError, "result": None}
    try:
        scope = runpy.run_path(path, init_globals=scope, run_name="__main__")
        message = {"done": True, "result": scope.get("result")}
        try:
            line = json.dumps(message, ensure_ascii=False)
        except (TypeError, ValueError):
            line = json.dumps({"done": False, "kind": "invalid_result",
                               "error": "la variable result doit contenir une valeur JSON"})
    except ToolError as error:
        line = json.dumps({"done": False, "kind": error.kind, "error": str(error)})
    except BaseException as error:  # noqa: B036 -- toute erreur du script devient une sortie structuree
        if isinstance(error, SystemExit) and error.code == 70:
            raise
        tail = traceback.format_exc().strip().splitlines()[-6:]
        line = json.dumps({"done": False, "kind": "script_error", "error": "\n".join(tail)})
    channel_out.write(line + "\n")
    channel_out.flush()


if __name__ == "__main__":
    main(sys.argv[1])
