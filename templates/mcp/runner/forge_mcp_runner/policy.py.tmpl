"""Politique d'appel des outils (issue #75, CE-04).

`policy.json` :
    {"allow": ["github.*", "playwright.browser_snapshot"], "sensitive": ["github.*_issue"]}

- Un outil hors de `allow` est refuse ; sans fichier de politique, tout est refuse.
- Un outil sensible exige une confirmation explicite (`--confirm server.outil`,
  nom exact, donnee par l'utilisateur) : outil liste dans `sensitive`, ou tout
  outil que le serveur n'annonce pas en lecture seule (`readOnlyHint` absent ou
  faux : par defaut le protocole MCP le considere comme potentiellement
  destructeur). Les annotations sont des indications du serveur, pas une
  garantie : la liste `allow` reste la protection principale.
"""
import fnmatch
import json

from .client import McpError


class Policy:
    def __init__(self, allow=(), sensitive=()):
        self.allow = tuple(allow)
        self.sensitive = tuple(sensitive)

    @classmethod
    def load(cls, path):
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError:
            return cls()
        except (OSError, ValueError):
            raise McpError("invalid_config", "politique illisible : %s" % path)
        if not isinstance(data, dict):
            raise McpError("invalid_config", "politique invalide : %s" % path)
        lists = []
        for key in ("allow", "sensitive"):
            value = data.get(key, [])
            if not isinstance(value, list) or not all(isinstance(p, str) and "." in p for p in value):
                raise McpError("invalid_config", "politique invalide : %s doit etre une liste de motifs serveur.outil"
                               % key)
            lists.append(value)
        return cls(*lists)

    def _matches(self, patterns, qualified):
        return any(fnmatch.fnmatchcase(qualified, pattern) for pattern in patterns)

    def allowed(self, qualified):
        return self._matches(self.allow, qualified)

    def check(self, qualified, tool, confirmed):
        """None si l'appel est permis, sinon (motif, message)."""
        if not self.allowed(qualified):
            return "refused", "outil non autorise par la politique : %s" % qualified
        read_only = (tool.get("annotations") or {}).get("readOnlyHint") is True
        if (self._matches(self.sensitive, qualified) or not read_only) and qualified not in confirmed:
            return "confirmation_required", ("operation sensible : %s exige --confirm %s, donne par l'utilisateur"
                                             % (qualified, qualified))
        return None
