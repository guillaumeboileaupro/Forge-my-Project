# Extension VS Code Forge-my-Project (livraison locale LT01-08)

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

## Installation (Linux, usage privé)

Prérequis : VS Code 1.90 ou plus (testé avec 1.146), Python 3.11 ou plus, une copie de ce dépôt (le moteur n'est pas embarqué dans le VSIX). Node.js n'est utile que pour les tests.

1. Construire le VSIX depuis la racine du dépôt : `python3 scripts/build_vsix.py`. Le fichier est écrit dans `.tmp-vsix/` (ignoré par Git) ; deux constructions du même code donnent le même fichier, octet pour octet.
2. Installer : `code --install-extension .tmp-vsix/forge-my-project-2.0.0.vsix` (ou le fichier joint a la release GitHub v2.0.0) (ou, dans VS Code : Extensions, menu « … », « Installer à partir d'un VSIX »).
3. Régler, dans les paramètres de l'utilisateur :
   - `forge.enginePath` : **obligatoire une fois installée**, dossier de ce dépôt (celui qui contient `server.py`). Vide, l'extension cherche le moteur à côté d'elle-même, ce qui ne marche qu'en développement.
   - `forge.pythonPath` : interpréteur Python 3.11 ou plus, si `python3` est plus ancien.
4. Ouvrir un dossier de projet, puis l'icône Forge-my-Project dans la barre d'activité. Le moteur démarre à la première action ; « Forge : État du moteur » le confirme.

Mise à jour : mettre le dépôt à jour, reconstruire le VSIX, le réinstaller par la même commande (la version installée est remplacée). Désinstallation : `code --uninstall-extension forge-local.forge-my-project`. L'extension ne laisse rien d'autre que ses réglages et l'état de sa vue dans le profil VS Code.

## Dépannage

| Message ou symptôme | Cause | Action |
| --- | --- | --- |
| « Moteur Forge introuvable (non configuré) » | `forge.enginePath` vide ou sans `server.py` | Régler `forge.enginePath` sur le dossier du dépôt |
| « Python introuvable » ou « trop ancien » | `forge.pythonPath` absent ou antérieur à 3.11 | Régler `forge.pythonPath` sur un Python 3.11+ |
| « Aucun dossier de workspace » | Aucun dossier ouvert | Ouvrir le dossier du projet (Fichier, Ouvrir le dossier) |
| « Contrat du moteur incompatible » | Extension et dépôt de versions différentes | Reconstruire et réinstaller le VSIX depuis le dépôt à jour |
| Écriture refusée | Confirmation annulée, contrôle critique, ou destination hors workspace | Relire les diagnostics ; la destination est toujours le workspace ouvert |

Journal du moteur : panneau Sortie, canal « Forge-my-Project ». Support : usage privé, problèmes à ouvrir dans les issues du dépôt avec la version de VS Code, de Python et le journal du moteur (sans jeton ni donnée personnelle).

## Tests

- Tests : `FORGE_TEST_PYTHON=<python 3.11+> node --test vscode/test/*.test.js` (Node 18+).
- Recette dans VS Code réel (LT01-07) : `FORGE_TEST_PYTHON=<python 3.11+> node vscode/e2e/launch.js`. VS Code installé, écran virtuel `xvfb-run`, profil, extensions, workspace et `HOME` isolés dans `.tmp-vscode-e2e-*` du dépôt puis supprimés ; votre profil VS Code n'est jamais touché. Absente de la CI (VS Code non installé).
- Livraison (LT01-08) : `node vscode/e2e/launch.js --vsix` construit le VSIX, l'installe par `code --install-extension` dans ce profil isolé et rejoue la même recette sur l'extension installée. Les deux modes : `FORGE_VSCODE_E2E=1 python3 -m unittest tests.test_e2e_vscode_real`.
- Vue dans Firefox (page réelle, API VS Code simulée) : `FORGE_E2E=1 python3 -m unittest tests.test_e2e_vscode_view_firefox`.

Usage privé (aucune publication, cf. décision LT-01 du 29/11/2026).
