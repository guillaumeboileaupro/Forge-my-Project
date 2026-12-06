"""Catalogue local des outils MCP et son cache (issue #75, CE-03).

- Recherche par mots-cles sur le nom et la description courte : seuls ces
  champs reviennent au modele ; le schema detaille est charge a la demande
  (`describe`).
- Cache `.mcp-cache/catalog.json` (le dossier s'ignore lui-meme pour Git) :
  une entree par serveur, invalidee si sa configuration change, si elle est
  plus ancienne que `ttl`, ou si le runner observe une liste d'outils
  differente (empreinte) lors d'une execution.
- Les descriptions viennent des serveurs : ce sont des donnees non fiables,
  tronquees et jamais interpretees comme des instructions.
"""
import hashlib
import json
import os
import time

from .client import McpError, connect

CACHE_VERSION = 1
CACHE_FILE = "catalog.json"
DEFAULT_TTL = 24 * 3600
SHORT_DESCRIPTION = 160


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def config_fingerprint(entry):
    """Empreinte de l'entree de configuration (seulement des noms de variables, jamais de secret)."""
    return _digest(entry)


def tools_fingerprint(tools):
    return _digest(sorted(([t.get("name"), t.get("description"), t.get("inputSchema"), t.get("annotations")]
                           for t in tools), key=lambda item: str(item[0])))


def _keep(tool):
    """Champs conserves d'un outil ; le reste de la reponse du serveur est ignore."""
    return {"name": tool["name"], "description": str(tool.get("description") or ""),
            "inputSchema": tool.get("inputSchema") if isinstance(tool.get("inputSchema"), dict) else {},
            "annotations": tool.get("annotations") if isinstance(tool.get("annotations"), dict) else {}}


def is_read_only(tool):
    return (tool.get("annotations") or {}).get("readOnlyHint") is True


def prepare_cache_dir(path):
    os.makedirs(path, exist_ok=True)
    ignore = os.path.join(path, ".gitignore")
    if not os.path.exists(ignore):
        with open(ignore, "w", encoding="utf-8") as handle:
            handle.write("*\n")


class Catalog:
    def __init__(self, servers, cache_dir, connector=connect, ttl=DEFAULT_TTL, clock=time.time):
        self.servers = servers
        self.cache_dir = cache_dir
        self.path = os.path.join(cache_dir, CACHE_FILE)
        self.connector = connector
        self.ttl = ttl
        self.clock = clock
        self.errors = {}
        self._cache = self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict) or data.get("version") != CACHE_VERSION:
            return {}
        servers = data.get("servers")
        return servers if isinstance(servers, dict) else {}

    def _save(self):
        prepare_cache_dir(self.cache_dir)
        temporary = self.path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump({"version": CACHE_VERSION, "servers": self._cache}, handle, ensure_ascii=False)
        os.replace(temporary, self.path)

    def _fresh(self, server_id):
        cached = self._cache.get(server_id)
        return (isinstance(cached, dict) and cached.get("config") == config_fingerprint(self.servers[server_id])
                and self.clock() - float(cached.get("fetched_at", 0)) < self.ttl
                and isinstance(cached.get("tools"), list))

    def update(self, server_id, tools):
        """Enregistre une liste d'outils observee ; renvoie True si elle differait du cache."""
        kept = [_keep(t) for t in tools]
        fingerprint = tools_fingerprint(kept)
        previous = self._cache.get(server_id) or {}
        changed = previous.get("tools_fingerprint") != fingerprint
        self._cache[server_id] = {"config": config_fingerprint(self.servers[server_id]),
                                  "fetched_at": self.clock(), "tools_fingerprint": fingerprint, "tools": kept}
        self._save()
        return changed

    def refresh(self, server_ids=None, force=False):
        """Recharge les serveurs dont le cache n'est plus valable ; un serveur en echec n'arrete pas les autres."""
        for server_id in server_ids or sorted(self.servers):
            if not force and self._fresh(server_id):
                continue
            try:
                with self.connector(self.servers[server_id]) as session:
                    tools = session.list_tools()
            except McpError as error:
                self.errors[server_id] = {"kind": error.kind, "message": str(error)}
                continue
            self.errors.pop(server_id, None)
            self.update(server_id, tools)

    def tools(self, server_id):
        if server_id not in self.servers:
            raise McpError("unknown_server", "serveur inconnu : %s" % server_id)
        cached = self._cache.get(server_id) or {}
        return cached.get("tools") or []

    def search(self, query, limit=10):
        terms = [t for t in str(query).lower().split() if t]
        hits = []
        for server_id in sorted(self.servers):
            for tool in self.tools(server_id):
                name, description = tool["name"].lower(), tool["description"].lower()
                score = sum(3 * (t in name) + (t in description) for t in terms) if terms else 1
                if score:
                    hits.append((-score, server_id, tool))
        hits.sort(key=lambda hit: (hit[0], hit[1], hit[2]["name"]))
        return [{"tool": "%s.%s" % (server_id, tool["name"]),
                 "description": tool["description"][:SHORT_DESCRIPTION],
                 "read_only": is_read_only(tool)} for _, server_id, tool in hits[:max(1, int(limit))]]

    def describe(self, qualified):
        server_id, _, name = str(qualified).partition(".")
        for tool in self.tools(server_id):
            if tool["name"] == name:
                return {"tool": qualified, "description": tool["description"],
                        "inputSchema": tool["inputSchema"], "annotations": tool["annotations"],
                        "read_only": is_read_only(tool)}
        raise McpError("unknown_tool", "outil inconnu : %s" % qualified)
