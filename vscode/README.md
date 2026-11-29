# Extension VS Code Forge-my-Project (préversion LT01-06)

Extension privée, Linux, installée par fichier VSIX (cadrage : `docs/LT01_VSCODE_SCOPING.md`). Aucune dépendance npm.

Elle lance le moteur local (`server.py`) en processus enfant : port libre en loopback, jeton de session aléatoire (`FORGE_SESSION_TOKEN`), contrat de l'API vérifié au démarrage. La racine d'écriture du moteur (`FORGE_WRITE_ROOT`) est le dossier parent du workspace, car le moteur refuse la racine elle-même comme destination ; l'extension impose le workspace comme seule destination. Le moteur s'arrête avec VS Code ou au changement de workspace.

Vue latérale « Forge-my-Project » (barre d'activité) : questionnaire compact (profil, nom, type, technologies avec prérequis et versions, agents, sécurité, serveurs MCP), aperçu du plan recalculé après la saisie, diagnostics et liste des fichiers prévus. Les réponses sont conservées dans l'état de la vue. La vue intégrée n'a aucun accès réseau : elle passe par l'extension, qui ne relaie que les routes en lecture (`catalog`, `plan`, `profiles`, `answers`). Chaque fichier prévu s'ouvre en aperçu dans un éditeur en lecture seule.

Écriture dans le workspace (LT01-05) :
1. « Valider et comparer » : validation des contenus par le moteur, puis comparaison avec le workspace (nouveau, identique, conflit, bloqué), sans aucune écriture.
2. Pour chaque conflit : « Voir le diff » (diff natif de VS Code), puis conserver, remplacer (sauvegarde) ou fusion automatique quand elle est sûre.
3. Contrôles NON VERIFIE à confirmer s'il y en a ; un contrôle critique bloque l'écriture.
4. « Écrire dans le workspace » : confirmation modale de VS Code, puis écriture par le moteur avec sauvegarde dans `.forge-backup/` et annulation complète en cas d'échec.

La destination est toujours le dossier du workspace, fixée par l'extension : la vue ne peut ni la choisir ni contourner la confirmation.

Parité avec le moteur (LT01-06), toujours sur action explicite :
- contrôles en ligne (packages, versions, vulnérabilités, serveurs MCP ; skills) appliqués au plan, puis transmis à la validation, la comparaison et l'écriture, et retirés à toute modification ;
- skills externes : recherche GitHub, approbation après examen (case obligatoire pour une source non reconnue), refus, retrait, vérification des approbations ; lien d'examen au commit approuvé ;
- protection de branche GitHub : commande préparée en lecture seule, copiable, jamais exécutée.

Commandes (palette, catégorie « Forge ») : ouvrir le questionnaire, démarrer, arrêter, état du moteur.

Réglages : `forge.pythonPath` (Python 3.11+), `forge.enginePath` (dossier de Forge-my-Project).

- Tests : `node --test vscode/test/*.test.js` (Node 18+).
- Recette dans VS Code réel (LT01-07) : `FORGE_TEST_PYTHON=<python 3.11+> node vscode/e2e/launch.js` (ou `FORGE_VSCODE_E2E=1 python3 -m unittest tests.test_e2e_vscode_real`). VS Code installé, écran virtuel `xvfb-run`, profil, extensions et workspace isolés dans `.tmp-vscode-e2e-*` du dépôt puis supprimés ; votre profil VS Code n'est jamais touché. Absente de la CI (VS Code non installé).
- Vue dans Firefox (page réelle, API VS Code simulée) : `FORGE_E2E=1 python3 -m unittest tests.test_e2e_vscode_view_firefox`.
- VSIX : `python3 scripts/build_vsix.py` (fichier écrit dans `.tmp-vsix/`, ignoré par Git).
- Installation locale : `code --install-extension .tmp-vsix/forge-my-project-0.4.0.vsix`.

Usage privé (aucune publication, cf. décision LT-01 du 29/11/2026).
