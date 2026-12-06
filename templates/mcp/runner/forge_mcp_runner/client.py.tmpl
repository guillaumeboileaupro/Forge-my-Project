"""Client MCP minimal, bibliotheque standard uniquement (issue #75, CE-02).

Transports :
- stdio : processus enfant, messages JSON-RPC 2.0 un par ligne (UTF-8, sans
  saut de ligne interne) ;
- HTTP « streamable » : POST JSON-RPC, reponse `application/json` ou
  `text/event-stream` ; en-tete `Mcp-Session-Id` renvoye s'il est attribue.

Interface exposee au runner : `list_tools()`, `call_tool(name, arguments)`,
`close()`. Aucune valeur secrete n'est ecrite ni journalisee : les jetons sont
lus dans les variables d'environnement designees par `${VAR}` et masques dans
les messages d'erreur.
"""
import itertools
import json
import os
import queue
import re
import subprocess
import threading
import urllib.error
import urllib.request

PROTOCOL_VERSION = "2025-06-18"
SUPPORTED_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
CLIENT_INFO = {"name": "forge-mcp-runner", "version": "0.1.0"}
DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_MESSAGE = 4 * 1024 * 1024
_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


class McpError(Exception):
    """Erreur explicite ; `kind` est stable et sert aux sorties structurees du runner."""

    def __init__(self, kind, message, secrets=()):
        for secret in secrets:
            if secret:
                message = message.replace(secret, "***")
        super().__init__(message)
        self.kind = kind


def expand(value, env, missing):
    """Remplace `${VAR}` par la variable d'environnement ; note les absentes."""
    def repl(match):
        name = match.group(1)
        if name not in env:
            missing.append(name)
            return ""
        return env[name]
    return _VAR.sub(repl, value)


class _Session:
    """Protocole commun : initialisation, pagination de tools/list, tools/call."""

    def __init__(self, timeout, max_message):
        self.timeout = timeout
        self.max_message = max_message
        self.secrets = ()
        self._ids = itertools.count(1)
        self.server_info = None

    def _exchange(self, message, timeout):
        raise NotImplementedError

    def _notify(self, message):
        raise NotImplementedError

    def request(self, method, params=None, timeout=None):
        message = {"jsonrpc": "2.0", "id": next(self._ids), "method": method}
        if params is not None:
            message["params"] = params
        reply = self._exchange(message, self.timeout if timeout is None else timeout)
        if "error" in reply:
            error = reply["error"] if isinstance(reply["error"], dict) else {}
            raise McpError("server_error", "%s : %s (code %s)" % (
                method, str(error.get("message", "erreur"))[:500], error.get("code")), self.secrets)
        result = reply.get("result")
        if not isinstance(result, dict):
            raise McpError("protocol", "%s : resultat absent ou invalide" % method)
        return result

    def initialize(self):
        result = self.request("initialize", {
            "protocolVersion": PROTOCOL_VERSION, "capabilities": {}, "clientInfo": CLIENT_INFO})
        version = result.get("protocolVersion")
        if version not in SUPPORTED_VERSIONS:
            raise McpError("protocol", "version de protocole non prise en charge : %r" % (version,))
        self.protocol_version = version
        self.server_info = result.get("serverInfo")
        self._notify({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return result

    def list_tools(self):
        tools, cursor, pages = [], None, 0
        while True:
            pages += 1
            if pages > 100:
                raise McpError("protocol", "tools/list : pagination sans fin")
            result = self.request("tools/list", {"cursor": cursor} if cursor else {})
            page = result.get("tools")
            if not isinstance(page, list):
                raise McpError("protocol", "tools/list : liste d'outils absente")
            tools.extend(t for t in page if isinstance(t, dict) and isinstance(t.get("name"), str))
            cursor = result.get("nextCursor")
            if not cursor:
                return tools

    def call_tool(self, name, arguments=None, timeout=None):
        if not isinstance(name, str) or not name:
            raise McpError("invalid_argument", "nom d'outil invalide")
        if arguments is not None and not isinstance(arguments, dict):
            raise McpError("invalid_argument", "les arguments doivent etre un objet JSON")
        return self.request("tools/call", {"name": name, "arguments": arguments or {}}, timeout)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class StdioSession(_Session):
    def __init__(self, command, args=(), env=None, cwd=None, timeout=DEFAULT_TIMEOUT,
                 max_message=DEFAULT_MAX_MESSAGE):
        super().__init__(timeout, max_message)
        try:
            self._proc = subprocess.Popen(
                [command, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, env=env, cwd=cwd)
        except OSError as exc:
            raise McpError("server_unavailable", "serveur stdio introuvable ou non executable : %s (%s)"
                           % (command, exc.strerror or exc.__class__.__name__))
        self._lines = queue.Queue()
        self._lock = threading.Lock()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        stream = self._proc.stdout
        while True:
            line = stream.readline(self.max_message + 1)
            if not line:
                self._lines.put(None)
                return
            if len(line) > self.max_message:
                self._lines.put(McpError("too_large", "message du serveur trop volumineux (> %d octets)"
                                         % self.max_message))
                return
            self._lines.put(line)

    def _send(self, message):
        data = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
        try:
            self._proc.stdin.write(data)
            self._proc.stdin.flush()
        except (BrokenPipeError, OSError):
            raise McpError("server_unavailable", "le serveur stdio s'est arrete")

    def _notify(self, message):
        with self._lock:
            self._send(message)

    def _exchange(self, message, timeout):
        with self._lock:
            self._send(message)
            while True:
                try:
                    item = self._lines.get(timeout=timeout)
                except queue.Empty:
                    self.close(force=True)
                    raise McpError("timeout", "%s : delai de %.1f s depasse" % (message["method"], timeout))
                if item is None:
                    raise McpError("server_unavailable", "le serveur stdio s'est arrete")
                if isinstance(item, McpError):
                    self.close(force=True)
                    raise item
                try:
                    reply = json.loads(item)
                except ValueError:
                    continue  # ligne non JSON (journal du serveur) : ignoree
                if not isinstance(reply, dict):
                    continue
                if "method" in reply:
                    self._answer_server(reply)
                    continue
                if reply.get("id") == message["id"]:
                    return reply

    def _answer_server(self, message):
        """Requetes du serveur : ping accepte, le reste refuse (aucune capacite client)."""
        if "id" not in message:
            return  # notification
        if message["method"] == "ping":
            self._send({"jsonrpc": "2.0", "id": message["id"], "result": {}})
        else:
            self._send({"jsonrpc": "2.0", "id": message["id"],
                        "error": {"code": -32601, "message": "methode non prise en charge"}})

    def close(self, force=False):
        """Ferme stdin (arret propre) ; tue le serveur s'il ne s'arrete pas, ou d'emblee si `force`."""
        proc = getattr(self, "_proc", None)
        if proc is None:
            return
        if proc.poll() is None:
            if force:
                proc.kill()
            try:
                proc.stdin.close()
            except OSError:
                pass
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        for stream in (proc.stdin, proc.stdout):
            try:
                stream.close()
            except (OSError, ValueError):
                pass


class HttpSession(_Session):
    def __init__(self, url, headers=None, timeout=DEFAULT_TIMEOUT, max_message=DEFAULT_MAX_MESSAGE,
                 secrets=()):
        super().__init__(timeout, max_message)
        if not url.startswith(("https://", "http://127.0.0.1", "http://localhost")):
            raise McpError("invalid_config", "URL refusee (HTTPS requis hors boucle locale) : %s" % url)
        self.url = url
        self.headers = dict(headers or {})
        self.secrets = tuple(secrets)
        self.session_id = None

    def _post(self, message, timeout):
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   **self.headers}
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if getattr(self, "protocol_version", None):
            headers["MCP-Protocol-Version"] = self.protocol_version
        body = json.dumps(message, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
        try:
            response = urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as exc:
            exc.close()
            raise McpError("server_error", "HTTP %d pour %s" % (exc.code, message.get("method")), self.secrets)
        except (urllib.error.URLError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            kind = "timeout" if "timed out" in str(reason) else "server_unavailable"
            raise McpError(kind, "serveur HTTP injoignable : %s" % reason, self.secrets)
        return response

    def _notify(self, message):
        self._post(message, self.timeout).close()

    def _exchange(self, message, timeout):
        response = self._post(message, timeout)
        with response:
            session = response.headers.get("Mcp-Session-Id")
            if session and self.session_id is None:
                self.session_id = session
            kind = (response.headers.get("Content-Type") or "").split(";")[0].strip()
            try:
                data = response.read(self.max_message + 1)
            except OSError as exc:
                raise McpError("timeout" if "timed out" in str(exc) else "server_unavailable",
                               "lecture de la reponse interrompue : %s" % exc, self.secrets)
        if len(data) > self.max_message:
            raise McpError("too_large", "reponse du serveur trop volumineuse (> %d octets)" % self.max_message)
        if kind == "text/event-stream":
            return self._from_events(data.decode("utf-8", "replace"), message["id"])
        try:
            reply = json.loads(data)
        except ValueError:
            raise McpError("protocol", "reponse HTTP non JSON")
        if isinstance(reply, dict) and reply.get("id") == message["id"]:
            return reply
        raise McpError("protocol", "reponse HTTP sans identifiant correspondant")

    @staticmethod
    def _from_events(text, wanted):
        for block in re.split(r"\r?\n\r?\n", text):
            data = "\n".join(line[5:].lstrip(" ") for line in block.splitlines() if line.startswith("data:"))
            if not data:
                continue
            try:
                reply = json.loads(data)
            except ValueError:
                continue
            if isinstance(reply, dict) and reply.get("id") == wanted and "method" not in reply:
                return reply
        raise McpError("protocol", "flux SSE sans reponse a la requete")


def load_servers(path):
    """Lit `.mcp.json` (objet `mcpServers`) ; renvoie {id: entree}."""
    try:
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
    except OSError:
        raise McpError("invalid_config", "configuration MCP introuvable : %s" % path)
    except ValueError:
        raise McpError("invalid_config", "configuration MCP illisible (JSON invalide) : %s" % path)
    servers = document.get("mcpServers") if isinstance(document, dict) else None
    if not isinstance(servers, dict):
        raise McpError("invalid_config", "objet mcpServers absent : %s" % path)
    return servers


def connect(entry, env=None, cwd=None, timeout=DEFAULT_TIMEOUT, max_message=DEFAULT_MAX_MESSAGE):
    """Ouvre et initialise une session pour une entree de `.mcp.json`."""
    env = dict(os.environ if env is None else env)
    if not isinstance(entry, dict):
        raise McpError("invalid_config", "entree de serveur invalide")
    kind = entry.get("type") or ("http" if "url" in entry else "stdio")
    missing = []
    if kind == "http":
        headers = {str(k): expand(str(v), env, missing) for k, v in (entry.get("headers") or {}).items()}
        if missing:
            raise McpError("missing_secret", "variable(s) d'environnement absente(s) : %s" % ", ".join(sorted(set(missing))))
        secrets = [env[name] for name in _VAR.findall(json.dumps(entry.get("headers") or {})) if env.get(name)]
        session = HttpSession(str(entry.get("url", "")), headers, timeout, max_message, secrets)
    elif kind == "stdio":
        command = entry.get("command")
        args = entry.get("args") or []
        if not isinstance(command, str) or not isinstance(args, list):
            raise McpError("invalid_config", "commande stdio invalide")
        session = StdioSession(command, [str(a) for a in args], env, cwd, timeout, max_message)
    else:
        raise McpError("invalid_config", "transport non pris en charge : %r" % (kind,))
    try:
        session.initialize()
    except McpError:
        session.close()
        raise
    return session
