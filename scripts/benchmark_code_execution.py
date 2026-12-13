"""Benchmark hors ligne et deterministe du Code Execution MCP (issue #75, CE-07).

Compare, sur le serveur MCP simule (tests/fixtures/fake_mcp_server.py), deux facons
pour un agent d'obtenir la meme reponse :
- direct : schemas de tous les outils dans le contexte, puis chaque appel et son
  resultat brut recopies dans le contexte (agent MCP classique, sans chargement
  differe) ;
- direct-differe : idem, mais seuls les schemas des outils utilises sont comptes
  (approximation du chargement differe natif de Claude Code) ;
- runner : recherche dans le catalogue, schema du seul outil retenu, script
  d'enchainement et sortie bornee du runner.

Mesures : octets ajoutes au contexte (deterministes), jetons ESTIMES (octets / 4,
aucun tokenizer : ordre de grandeur seulement), appels d'outils, latence (depend de
la machine), taux de reussite, cache froid et chaud. Aucun reseau, aucune cle d'API.

    python3 scripts/benchmark_code_execution.py [--repeat 5] [--extra 60] [--json]
"""
import argparse
import json
import math
import os
import statistics
import sys
import tempfile
import textwrap
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNNER_SOURCE = ROOT / "templates" / "mcp" / "runner"
FAKE = ROOT / "tests" / "fixtures" / "fake_mcp_server.py"
BYTES_PER_TOKEN = 4


def _runner_package(folder):
    """Extrait le runner (templates .py.tmpl) dans un dossier importable."""
    for template in RUNNER_SOURCE.rglob("*.py.tmpl"):
        target = Path(folder) / template.relative_to(RUNNER_SOURCE).with_suffix("")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
    sys.path.insert(0, str(folder))


def size(value):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return len(text.encode("utf-8"))


SCENARIOS = [
    {
        "id": "S1-gros-resultat",
        "task": "Compter 2000 elements et donner le nom du dernier",
        "query": "elements numerotes",
        "tool": "list_items",
        "direct_calls": [("list_items", {"count": 2000})],
        "script": """
            items = tools.json(tools.call("fake.list_items", {"count": 2000}))["items"]
            result = {"count": len(items), "last": items[-1]["name"]}
        """,
        "expected": {"count": 2000, "last": "element-1999"},
    },
    {
        "id": "S2-enchainement",
        "task": "Lister 300 elements, filtrer les multiples de 50, faire echo de leurs noms",
        "query": "elements echo",
        "tool": "list_items",
        "direct_calls": [("list_items", {"count": 300})] + [("echo", {"text": "element-%d" % i})
                                                             for i in range(0, 300, 50)],
        "script": """
            items = tools.json(tools.call("fake.list_items", {"count": 300}))["items"]
            echoed = [tools.text(tools.call("fake.echo", {"text": i["name"]})) for i in items if i["id"] % 50 == 0]
            result = echoed
        """,
        "expected": ["element-%d" % i for i in range(0, 300, 50)],
    },
    {
        "id": "S3-appel-unique-court",
        "task": "Un seul echo court (cas ou le runner n'apporte rien)",
        "query": "texte",
        "tool": "echo",
        "direct_calls": [("echo", {"text": "bonjour"})],
        "script": """
            result = tools.text(tools.call("fake.echo", {"text": "bonjour"}))
        """,
        "expected": "bonjour",
    },
]


def direct(scenario, servers, connect):
    """Approche directe : appels et resultats bruts dans le contexte.

    Deux variantes d'une meme execution : `direct` charge les schemas de tous les outils ;
    `direct-differe` ne compte que les schemas des outils utilises (comme le chargement
    differe natif de Claude Code, tool search) : l'ecart restant vient des resultats bruts.
    """
    started = time.perf_counter()
    with connect(servers["fake"]) as session:
        tools = session.list_tools()
        exchanged, results = 0, []
        for name, arguments in scenario["direct_calls"]:
            exchanged += size({"name": name, "arguments": arguments})
            result = session.call_tool(name, arguments)
            exchanged += size(result)
            results.append(result)
    used = {name for name, _ in scenario["direct_calls"]}
    seconds = time.perf_counter() - started
    common = {"calls": len(scenario["direct_calls"]), "seconds": seconds, "ok": bool(results)}
    return (dict(common, context_bytes=size(tools) + exchanged),
            dict(common, context_bytes=size([t for t in tools if t["name"] in used]) + exchanged))


def runner_path(scenario, servers, folder, modules, cold):
    """Approche runner : recherche, schema de l'outil retenu, script, sortie bornee."""
    Catalog, Policy, Runner, Limits = modules
    cache = os.path.join(folder, ".mcp-cache")
    if cold and os.path.isdir(cache):
        for name in os.listdir(cache):
            os.unlink(os.path.join(cache, name))
    started = time.perf_counter()
    catalog = Catalog(servers, cache)
    catalog.refresh()
    found = catalog.search(scenario["query"], limit=5)
    detail = catalog.describe("fake." + scenario["tool"])
    script = textwrap.dedent(scenario["script"]).strip() + "\n"
    path = os.path.join(folder, "script.py")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(script)
    output = Runner(servers, Policy(["fake.*"], []), cache, Limits(), cwd=folder).run(path)
    # Durees des appels ramenees a 0 : leur nombre de chiffres varierait d'une execution a l'autre.
    seen = dict(output, calls=[dict(call, ms=0) for call in output["calls"]])
    context = size({"tools": found}) + size(detail) + size(script) + size(seen)
    return {"context_bytes": context, "calls": len(output["calls"]), "seconds": time.perf_counter() - started,
            "ok": output["ok"] and output["result"] == scenario["expected"]}


def run(repeat=5, extra=60):
    with tempfile.TemporaryDirectory(prefix="forge-bench-", dir=os.environ.get("TMPDIR")) as folder:
        _runner_package(os.path.join(folder, "runner"))
        from forge_mcp_runner.catalog import Catalog
        from forge_mcp_runner.client import connect
        from forge_mcp_runner.policy import Policy
        from forge_mcp_runner.runner import Limits, Runner
        modules = (Catalog, Policy, Runner, Limits)
        servers = {"fake": {"type": "stdio", "command": sys.executable,
                            "args": [str(FAKE), "stdio", "--extra", str(extra)]}}
        work = os.path.join(folder, "project")
        os.makedirs(work)
        rows = []
        for scenario in SCENARIOS:
            measures = {"direct": [], "direct-differe": [], "runner-froid": [], "runner-chaud": []}
            for _ in range(repeat):
                full, deferred = direct(scenario, servers, connect)
                measures["direct"].append(full)
                measures["direct-differe"].append(deferred)
                measures["runner-froid"].append(runner_path(scenario, servers, work, modules, cold=True))
                measures["runner-chaud"].append(runner_path(scenario, servers, work, modules, cold=False))
            for mode, items in measures.items():
                context = {m["context_bytes"] for m in items}
                rows.append({
                    "scenario": scenario["id"], "task": scenario["task"], "mode": mode,
                    "context_bytes": max(context), "deterministic": len(context) == 1,
                    "tokens_estimated": math.ceil(max(context) / BYTES_PER_TOKEN),
                    "calls": items[0]["calls"], "success_rate": sum(m["ok"] for m in items) / len(items),
                    "median_ms": round(statistics.median(m["seconds"] for m in items) * 1000, 1),
                })
        return {"repeat": repeat, "tools_on_server": 5 + extra, "bytes_per_token": BYTES_PER_TOKEN,
                "python": sys.version.split()[0], "rows": rows}


def markdown(report):
    lines = ["| Scenario | Mode | Octets de contexte | Jetons estimes | Appels | Reussite | Latence mediane (ms) |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for row in report["rows"]:
        lines.append("| %s | %s | %d | %d | %d | %d %% | %.1f |" % (
            row["scenario"], row["mode"], row["context_bytes"], row["tokens_estimated"], row["calls"],
            round(row["success_rate"] * 100), row["median_ms"]))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--extra", type=int, default=60, help="outils synthetiques ajoutes au serveur simule")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = run(args.repeat, args.extra)
    print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else markdown(report))
    return 0 if all(r["success_rate"] == 1 and r["deterministic"] for r in report["rows"]) else 1


if __name__ == "__main__":
    sys.exit(main())
