# Extension VS Code Forge-my-Project (préversion LT01-04)

Extension privée, Linux, installée par fichier VSIX (cadrage : `docs/LT01_VSCODE_SCOPING.md`). Aucune dépendance npm.

Elle lance le moteur local (`server.py`) en processus enfant : port libre en loopback, jeton de session aléatoire (`FORGE_SESSION_TOKEN`), écriture limitée au dossier du workspace (`FORGE_WRITE_ROOT`), contrat de l'API vérifié au démarrage. Le moteur s'arrête avec VS Code ou au changement de workspace.

Vue latérale « Forge-my-Project » (barre d'activité) : questionnaire compact (profil, nom, type, technologies avec prérequis et versions, agents, sécurité, serveurs MCP), aperçu du plan recalculé après la saisie, diagnostics et liste des fichiers prévus. Les réponses sont conservées dans l'état de la vue. La vue intégrée n'a aucun accès réseau : elle passe par l'extension, qui ne relaie que les routes en lecture (`catalog`, `plan`, `profiles`, `answers`). L'écriture dans le workspace arrive avec LT01-05.

Commandes (palette, catégorie « Forge ») : ouvrir le questionnaire, démarrer, arrêter, état du moteur.

Réglages : `forge.pythonPath` (Python 3.11+), `forge.enginePath` (dossier de Forge-my-Project).

- Tests : `node --test vscode/test/*.test.js` (Node 18+).
- Vue dans Firefox (page réelle, API VS Code simulée) : `FORGE_E2E=1 python3 -m unittest tests.test_e2e_vscode_view_firefox`.
- VSIX : `python3 scripts/build_vsix.py` (fichier écrit dans `.tmp-vsix/`, ignoré par Git).
- Installation locale : `code --install-extension .tmp-vsix/forge-my-project-0.2.0.vsix`.

Usage privé (aucune publication, cf. décision LT-01 du 29/11/2026).
