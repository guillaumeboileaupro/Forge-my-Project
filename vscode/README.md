# Extension VS Code Forge-my-Project (préversion LT01-03)

Extension privée, Linux, installée par fichier VSIX (cadrage : `docs/LT01_VSCODE_SCOPING.md`). Aucune dépendance npm.

Elle lance le moteur local (`server.py`) en processus enfant : port libre en loopback, jeton de session aléatoire (`FORGE_SESSION_TOKEN`), écriture limitée au dossier du workspace (`FORGE_WRITE_ROOT`), contrat de l'API vérifié au démarrage. Le moteur s'arrête avec VS Code ou au changement de workspace.

Commandes (palette, catégorie « Forge ») : démarrer, arrêter, état du moteur. Le questionnaire et l'écriture arrivent avec LT01-04 et LT01-05.

Réglages : `forge.pythonPath` (Python 3.11+), `forge.enginePath` (dossier de Forge-my-Project).

- Tests : `node --test vscode/test/*.test.js` (Node 18+).
- VSIX : `python3 scripts/build_vsix.py` (fichier écrit dans `.tmp-vsix/`, ignoré par Git).
- Installation locale : `code --install-extension .tmp-vsix/forge-my-project-0.1.0.vsix`.

Usage privé (aucune publication, cf. décision LT-01 du 29/11/2026).
