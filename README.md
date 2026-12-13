# Forge-my-Project

![Forge-my-Project](assets/banner.svg)

Outil local qui prepare l'environnement de developpement d'un nouveau projet (AGENTS.md, skills, documentation, hooks, CI, securite, MCP optionnels) a partir d'un questionnaire dans Firefox. Sans IA embarquee, sans code metier, sans creation ni push de depot.

## Demarrage

Python 3.11+, sans dependances externes.

```bash
./installer.sh               # verification locale, sans sudo ni acces reseau
./start.sh                   # demarrage recommande sous Linux
```

`installer.sh` est idempotent : il verifie Linux, les fichiers requis et la presence d'un Python 3.11 ou plus recent. Il n'installe aucun paquet, ne contacte aucun registre et n'utilise jamais `sudo`. Relancer la commande ne modifie pas le depot. Pour imposer un interpreteur precis : `FORGE_PYTHON=/chemin/vers/python3.12 ./installer.sh`.

`start.sh` fonctionne depuis n'importe quel repertoire, y compris si le chemin du depot contient des espaces. Il selectionne un Python 3.11+ puis delegue a `start.py`, qui reutilise Forge s'il tourne deja sur le port demande ou choisit le premier port libre. Options : `--port N` (premier port essaye), `--no-browser`, `--new` (nouveau serveur meme si Forge tourne deja). `python3 start.py` et `python3.12 server.py` restent possibles; le second conserve le port fixe 8765.

En cas d'erreur, installer Python 3.11+ avec le gestionnaire de paquets de la distribution puis relancer `./installer.sh`. Les scripts sont POSIX `/bin/sh` et valides sur Linux; Ubuntu est couvert par la CI. macOS et Windows ne sont pas pris en charge par ces scripts.

Ouvrir l'adresse affichee (par defaut http://127.0.0.1:8765) dans Firefox : parcours en panneaux (etapes, questionnaire, apercu du plan, editeur a onglets, diagnostics), themes clair/sombre, densite et palette de commandes `Ctrl+K`. L'interface precedente reste disponible sur http://127.0.0.1:8765/v1 pendant la transition. Fonctions communes : formulaire par sections (projet, technologies avec recherche, agents, securite, skills et MCP, verification), suggestion d'architecture modifiable, confirmation explicite des avertissements, explorateur des fichiers generes, edition et validation des contenus, puis telechargement de l'archive ZIP ou ecriture dans un dossier local. Les fichiers modifies sont signales et peuvent etre retablis avant validation ; le contenu edite est controle (secrets, configurations MCP et hooks, skills). L'ecriture locale compare d'abord le dossier choisi (nouveau, identique, conflit avec diff), demande une decision pour chaque conflit (conserver, remplacer, fusionner) et une confirmation, sauvegarde les fichiers remplaces dans `.forge-backup/` et annule tout en cas d'echec : voir docs/LOCAL_WRITE.md (operations et restauration). Les controles en ligne (registres, my-skills) sont des cases a cocher explicites ; les skills externes sont recherches a la demande et copies uniquement apres approbation, au commit et a l'empreinte approuves. Le formulaire historique reste disponible sur http://127.0.0.1:8765/legacy.

Les reponses sont sauvegardees automatiquement dans le navigateur et restaurees a la reouverture. Des profils predefinis (Python API/CLI/bibliotheque/Django, TypeScript React/Express, CLI Rust et Go, bibliotheque Java Maven) et des profils personnels (stockes dans `~/.config/forge-my-project/profiles.json`) se chargent dans le questionnaire; les reponses s'exportent et s'importent en JSON valide par le serveur.

L'etape de verification contient aussi l'assistant E09 de protection de branche GitHub. Il inspecte explicitement un depot et une branche avec la CLI `gh`, affiche les checks reellement observes, les permissions et un apercu, puis prepare une commande a copier. Il ne l'execute jamais : voir [docs/BRANCH_PROTECTION.md](docs/BRANCH_PROTECTION.md).

## Tests

```bash
python3 -m unittest discover -s tests -v
FORGE_E2E=1 python3 -m unittest tests.test_e2e_firefox -v   # recette Firefox headless (geckodriver requis)
```

## Architecture

Extension VS Code privee (preversion, LT-01) : voir `vscode/README.md`.

`generator.py` reste la facade compatible. La validation et la generation historiques sont isolees sous `forge/`, le formulaire sous `ui/` et ses textes generes sous `templates/legacy/`. Les interfaces stables et les zones reservees au developpement parallele sont documentees dans `docs/CONTRACTS.md`.

## Moteur technique (apercu, sans ecriture)

```bash
python3 -m forge plan spec.json             # diagnostics et fichiers prevus
python3 -m forge plan spec.json --verify    # + verification registres/OSV (reseau)
python3 -m forge show spec.json AGENTS.md   # contenu d'un document rendu
```

Voir docs/ENGINE.md.

## Portee de cette version

Genere un AGENTS.md detaille, des skills, la documentation (architecture, plan, TODO, securite, tests, dependances, ADR, contribution avec la commande de protection de branche), des hooks Git et d'agents et une CI GitHub Actions operationnelle (executee pour les neuf profils predefinis par la CI de ce depot), selon les technologies, les agents et les options choisis. Les serveurs MCP ne sont configures que sur selection explicite (catalogue verifie, permissions minimales, aucun secret) et ne sont ni installes ni demarres par l'outil. Option Code Execution MCP, desactivee par defaut et proposee seulement avec un serveur MCP choisi : runner local `tools/mcp_runner/` (Python, sans dependance) et skill `mcp-code-execution` pour Claude Code et Codex, qui enchainent des outils MCP dans un script borne (voir docs/MCP.md du projet genere). Ne garantit pas qu'un projet genere est exempt de vulnerabilites.

## Plateformes et configuration

- Linux : teste (unitaires, integration, recette Firefox headless, recette finale T18). macOS : non teste ; l'ecriture locale repose sur des API POSIX disponibles (dir_fd, O_NOFOLLOW). Windows : non teste ; l'ecriture locale y est refusee, le ZIP reste disponible.
- `FORGE_WRITE_ROOT` : racine autorisee pour l'ecriture locale (defaut : dossier personnel). `FORGE_PROFILES_FILE` ou `XDG_CONFIG_HOME` : emplacement des profils personnels.
- Exigences, preuves et recette : docs/TRACEABILITY.md et docs/ACCEPTANCE.md.

## Regles

- Une seule PR ouverte pour le developpement dirige par agent.
- Ne jamais inventer de package ou d'API.
- Bloquer l'utilisation de secrets en clair.
- Ne pas fusionner sans tests, verification des dependances et revue de securite.
- Maintenance et anomalies : docs/MAINTENANCE.md ; releases : docs/RELEASES.md ; historique : CHANGELOG.md.
