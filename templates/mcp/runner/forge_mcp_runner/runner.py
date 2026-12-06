"""Execution bornee d'un script d'enchainement d'outils MCP (issue #75, CE-04).

Le script de l'agent tourne dans un processus enfant (`child.py`) sans secret
ni session ; chaque appel d'outil passe par le parent, qui applique la
politique, compte les appels, borne le temps et la memoire, journalise sans
argument ni resultat, et ne renvoie au modele qu'un resultat borne :
    {"ok": bool, "result": ..., "truncated": bool, "calls": [...], "error": {...} | null}
L'isolation forte reste celle du bac a sable natif de l'agent (Claude Code,
Codex) : le runner ne la remplace pas.
"""
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time

from .catalog import Catalog, prepare_cache_dir
from .client import DEFAULT_MAX_MESSAGE, McpError, connect

CHILD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "child.py")
LOG_FILE = "calls.log"
LOG_LIMIT = 1024 * 1024
CHILD_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "HOME", "SYSTEMROOT", "TMPDIR", "TEMP", "TMP")


class Limits:
    def __init__(self, timeout=60.0, max_calls=50, max_output=8000, memory_mb=512,
                 max_message=DEFAULT_MAX_MESSAGE):
        self.timeout = float(timeout)
        self.max_calls = int(max_calls)
        self.max_output = int(max_output)
        self.memory_mb = int(memory_mb)
        self.max_message = int(max_message)


def _limit_resources(limits):
    def apply():
        try:
            import resource
        except ImportError:  # Windows : seules les limites de temps et de taille s'appliquent
            return
        memory = limits.memory_mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        cpu = int(limits.timeout) + 1
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
    return apply if os.name == "posix" else None


class Runner:
    def __init__(self, servers, policy, cache_dir, limits=None, connector=connect, env=None, cwd=None):
        self.servers = servers
        self.policy = policy
        self.cache_dir = cache_dir
        self.limits = limits or Limits()
        self.connector = connector
        self.env = dict(os.environ if env is None else env)
        self.cwd = cwd
        self.catalog = Catalog(servers, cache_dir, connector)
        self.sessions = {}
        self.tools = {}
        self.calls = []
        self.secrets = sorted({self.env[v] for v in self._secret_names() if self.env.get(v)}, key=len, reverse=True)

    def _secret_names(self):
        return set(re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", json.dumps(self.servers)))

    def _mask(self, text):
        for secret in self.secrets:
            text = text.replace(secret, "***")
        return text

    # -- appels d'outils, dans le parent --------------------------------------------------------
    def _session(self, server_id, deadline):
        if server_id not in self.sessions:
            if server_id not in self.servers:
                raise McpError("unknown_server", "serveur inconnu : %s" % server_id)
            session = self.connector(self.servers[server_id], env=self.env, cwd=self.cwd,
                                     timeout=max(0.1, deadline - time.monotonic()),
                                     max_message=self.limits.max_message)
            self.sessions[server_id] = session
            tools = session.list_tools()  # annotations courantes : jamais celles du cache pour la politique
            self.tools[server_id] = {t["name"]: t for t in tools}
            self.catalog.update(server_id, tools)
        return self.sessions[server_id]

    def _call(self, qualified, arguments, confirmed, deadline):
        qualified = str(qualified)
        server_id, _, name = qualified.partition(".")
        if len(self.calls) >= self.limits.max_calls:
            raise McpError("max_calls", "nombre maximal d'appels atteint (%d)" % self.limits.max_calls)
        if not name:
            raise McpError("invalid_argument", "nom d'outil attendu sous la forme serveur.outil : %s" % qualified)
        if not self.policy.allowed(qualified):  # avant toute connexion au serveur
            raise McpError("refused", "outil non autorise par la politique : %s" % qualified)
        session = self._session(server_id, deadline)
        tool = self.tools[server_id].get(name)
        if tool is None:
            raise McpError("unknown_tool", "outil inconnu : %s" % qualified)
        verdict = self.policy.check(qualified, tool, confirmed)
        if verdict:
            raise McpError(*verdict)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise McpError("timeout", "delai d'execution depasse")
        result = session.call_tool(name, arguments, timeout=remaining)
        if result.get("isError"):
            text = " ".join(b.get("text", "") for b in result.get("content", []) if isinstance(b, dict))
            raise McpError("tool_error", "%s : %s" % (qualified, text[:500] or "erreur de l'outil"))
        return result

    def _record(self, qualified, status, started, size):
        entry = {"tool": str(qualified)[:200], "status": status,
                 "ms": int((time.monotonic() - started) * 1000), "bytes": size}
        self.calls.append(entry)
        try:
            prepare_cache_dir(self.cache_dir)
            path = os.path.join(self.cache_dir, LOG_FILE)
            if os.path.exists(path) and os.path.getsize(path) > LOG_LIMIT:
                os.replace(path, path + ".1")
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(dict(entry, at=int(time.time()))) + "\n")
        except OSError:
            pass  # le journal ne doit jamais faire echouer l'execution

    # -- execution du script -------------------------------------------------------------------
    def run(self, script, confirmed=()):
        confirmed = set(confirmed)
        deadline = time.monotonic() + self.limits.timeout
        if not os.path.isfile(script):
            return self._output(False, error=("invalid_argument", "script introuvable : %s" % script))
        env = {k: self.env[k] for k in CHILD_ENV if k in self.env}
        try:
            child = subprocess.Popen([sys.executable, "-I", CHILD, os.path.abspath(script)], cwd=self.cwd, env=env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     preexec_fn=_limit_resources(self.limits))
        except OSError as error:
            return self._output(False, error=("internal", "lancement du script impossible : %s" % error.strerror))
        lines = queue.Queue()

        def read():
            while True:
                line = child.stdout.readline(self.limits.max_message + 1)
                lines.put(line)
                if not line or len(line) > self.limits.max_message:
                    return
        threading.Thread(target=read, daemon=True).start()
        try:
            return self._drive(child, lines, confirmed, deadline)
        finally:
            if child.poll() is None:
                child.kill()
            child.wait()
            for stream in (child.stdin, child.stdout):
                try:
                    stream.close()
                except (OSError, ValueError):
                    pass
            for session in self.sessions.values():
                session.close()
            self.sessions.clear()

    def _drive(self, child, lines, confirmed, deadline):
        while True:
            try:
                line = lines.get(timeout=max(0.0, deadline - time.monotonic()))
            except queue.Empty:
                return self._output(False, error=("timeout", "delai d'execution de %.0f s depasse" % self.limits.timeout))
            if not line:
                code = child.wait()
                kind = "resource_limit" if code < 0 else "script_error"
                return self._output(False, error=(kind, "le script s'est arrete sans resultat (code %s)" % code))
            if len(line) > self.limits.max_message:
                return self._output(False, error=("too_large", "message du script trop volumineux"))
            try:
                message = json.loads(line)
            except ValueError:
                return self._output(False, error=("protocol", "message du script illisible"))
            if "done" in message:
                if message["done"]:
                    return self._output(True, result=message.get("result"))
                return self._output(False, error=(message.get("kind", "script_error"), str(message.get("error"))))
            started = time.monotonic()
            qualified = message.get("call")
            try:
                result = self._call(qualified, message.get("arguments"), confirmed, deadline)
            except McpError as error:
                self._record(qualified, error.kind, started, 0)
                reply = {"ok": False, "kind": error.kind, "error": self._mask(str(error))}
            else:
                data = json.dumps({"ok": True, "result": result}, ensure_ascii=False)
                self._record(qualified, "ok", started, len(data.encode("utf-8")))
                reply = None
            line_out = data if reply is None else json.dumps(reply, ensure_ascii=False)
            try:
                child.stdin.write(line_out.encode("utf-8") + b"\n")
                child.stdin.flush()
            except OSError:
                return self._output(False, error=("script_error", "le script s'est arrete pendant un appel"))

    def _output(self, ok, result=None, error=None):
        truncated = False
        if ok:
            text = self._mask(json.dumps(result, ensure_ascii=False))
            if len(text) > self.limits.max_output:
                result, truncated = text[:self.limits.max_output], True
            else:
                result = json.loads(text)
        output = {"ok": ok, "result": result if ok else None, "truncated": truncated, "calls": self.calls,
                  "error": None if ok else {"kind": error[0], "message": self._mask(error[1])[:2000]}}
        return output
