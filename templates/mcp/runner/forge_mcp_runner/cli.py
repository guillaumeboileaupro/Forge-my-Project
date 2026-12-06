"""Interface en ligne de commande du runner (issue #75) ; sortie toujours en JSON sur stdout.

    python3 tools/mcp_runner/mcp_run.py search "issues pull request" [--limit 10] [--refresh]
    python3 tools/mcp_runner/mcp_run.py describe github.list_issues
    python3 tools/mcp_runner/mcp_run.py run script.py [--confirm serveur.outil] [--timeout 60]
        [--max-calls 50] [--max-output 8000] [--memory-mb 512]
"""
import argparse
import json
import os
import sys

from .catalog import Catalog
from .client import McpError, load_servers
from .policy import Policy
from .runner import Limits, Runner

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def parser():
    main = argparse.ArgumentParser(prog="mcp_run", description="Code Execution pour les outils MCP du projet.")
    main.add_argument("--root", default=".", help="racine du projet (defaut : dossier courant)")
    main.add_argument("--config", default=".mcp.json", help="configuration MCP, relative a la racine")
    main.add_argument("--policy", default=os.path.join(HERE, "policy.json"), help="liste des outils autorises")
    main.add_argument("--cache", default=".mcp-cache", help="dossier de cache, relatif a la racine")
    commands = main.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search", help="chercher un outil par mots-cles")
    search.add_argument("query", nargs="*")
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--refresh", action="store_true", help="recharger les listes d'outils")
    describe = commands.add_parser("describe", help="schema detaille d'un outil")
    describe.add_argument("tool")
    run = commands.add_parser("run", help="executer un script d'enchainement")
    run.add_argument("script")
    run.add_argument("--confirm", action="append", default=[], metavar="SERVEUR.OUTIL",
                     help="confirmation explicite de l'utilisateur pour un outil sensible (nom exact)")
    run.add_argument("--timeout", type=float, default=60.0)
    run.add_argument("--max-calls", type=int, default=50)
    run.add_argument("--max-output", type=int, default=8000)
    run.add_argument("--memory-mb", type=int, default=512)
    return main


def execute(args):
    root = os.path.abspath(args.root)
    servers = load_servers(os.path.join(root, args.config))
    cache = os.path.join(root, args.cache)
    if args.command in ("search", "describe"):
        catalog = Catalog(servers, cache)
        catalog.refresh(force=getattr(args, "refresh", False))
        if args.command == "search":
            return {"ok": True, "tools": catalog.search(" ".join(args.query), args.limit),
                    "unavailable": catalog.errors}
        return {"ok": True, "tool": catalog.describe(args.tool)}
    limits = Limits(args.timeout, args.max_calls, args.max_output, args.memory_mb)
    runner = Runner(servers, Policy.load(args.policy), cache, limits, cwd=root)
    return runner.run(os.path.join(root, args.script) if not os.path.isabs(args.script) else args.script,
                      args.confirm)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        output = execute(args)
    except McpError as error:
        output = {"ok": False, "error": {"kind": error.kind, "message": str(error)}}
    json.dump(output, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0 if output.get("ok") else 1
