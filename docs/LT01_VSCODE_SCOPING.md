# LT01-01 — Cadrage de l'extension VS Code

Activé par le propriétaire le 29/11/2026 (transfert de LT-01 dans le TODO actif), avant la stabilisation de la v2.0.0 : dérogation explicite à la condition 1 de `long-terme-ideas-project-liste.md`. Ce document est un cadrage : aucun code d'extension n'est écrit avant la validation des décisions de la section 7.

## 1. Objectif et périmètre

Initialiser le workspace ouvert dans VS Code avec Forge-my-Project, sans ouvrir le navigateur, en gardant l'application Linux.

- Dans le périmètre : interface d'accès VS Code, usage personnel sous Linux, installation locale par fichier VSIX.
- Hors périmètre : nouveau moteur, logique métier dupliquée en TypeScript, génération de code métier, publication sur le Marketplace (non décidée), autres systèmes d'exploitation.
- Source de vérité unique : le moteur Python (catalogues, règles, vérifications, sécurité, écriture).

## 2. Cas d'usage

| ID | Cas d'usage | Résultat attendu |
| --- | --- | --- |
| CU-1 | Initialiser un dossier vide ouvert dans VS Code | Questionnaire, aperçu, écriture dans le workspace après comparaison et confirmation |
| CU-2 | Compléter un projet existant | Comparaison avec l'existant, conflits résolus fichier par fichier, sauvegarde `.forge-backup/` |
| CU-3 | Charger un profil ou un export JSON | Mêmes profils et même format que l'application (`/api/profiles`, `/api/answers/validate`) |
| CU-4 | Relire les fichiers proposés | Ouverture dans des éditeurs VS Code en lecture, diff natif avec l'existant |
| CU-5 | Vérifier en ligne et choisir des skills | Actions explicites, jamais implicites ; mêmes contrôles NON VERIFIE |
| CU-6 | Diagnostiquer un échec | Python absent, moteur arrêté, refus du serveur : message clair et action proposée |

## 3. Faits établis dans le dépôt

- `python -m forge` (`forge/__main__.py`) ne couvre que l'aperçu (`plan`, `show`, `skills-search`, `local-catalog`) : pas de validation des éditions, de comparaison ni d'écriture.
- L'API HTTP locale (`server.py`, `forge/web.py`) couvre tout le parcours : plan, réponses, profils, skills, archive, destination, comparaison, écriture confirmée. Elle n'est pas versionnée (pas de numéro de contrat dans les réponses).
- Le serveur refuse toute intégration en cadre (`X-Frame-Options: DENY`, `frame-ancestors 'none'`) et toute origine autre que `http://127.0.0.1` ou `http://localhost` pour les modifications. L'interface web existante ne peut donc pas être affichée telle quelle dans une Webview, et c'est voulu.
- La racine d'écriture est fixée par `FORGE_WRITE_ROOT` ; une destination dans le dépôt de Forge est refusée.
- Poste du propriétaire : VS Code 1.146 et Node.js 20 installés ; Python 3.11+ requis par le moteur.

## 4. Options d'architecture

| Option | Principe | Pour | Contre |
| --- | --- | --- | --- |
| A. Webview chargeant l'interface web | La Webview affiche `http://127.0.0.1:port/` | Aucune UI à refaire | Bloqué par la CSP et le contrôle d'origine ; les assouplir affaiblit la protection contre les pages tierces |
| B. CLI JSON étendue | L'extension lance `python -m forge <commande>` par appel | Pas de serveur, contrat simple | Il faut porter validation, comparaison et écriture confirmée dans la CLI ; un processus par appel ; jetons de comparaison à conserver entre appels |
| C. Serveur local en processus enfant, extension mandataire | L'extension lance le serveur sur un port éphémère en loopback ; la Webview n'a aucun accès réseau et dialogue par `postMessage` avec l'extension, qui appelle l'API locale | Réutilise l'API complète et ses contrôles ; Webview sans réseau (CSP stricte) ; contrôle d'origine inchangé | Gestion du cycle de vie du processus ; contrat d'API à versionner |

**Recommandation : option C.** Elle garde un seul moteur, un seul contrat (l'API locale), et ne relâche aucune protection du serveur. B reste envisageable plus tard pour des commandes sans interface.

## 5. Conception proposée (option C)

- **Processus** : découverte de Python 3.11+ (réglage `forge.pythonPath`, sinon `python3`), lancement de `server.py` avec un port éphémère et `FORGE_WRITE_ROOT` égal au dossier du workspace ; attente de disponibilité ; arrêt à la fermeture du workspace ou de l'extension. Un seul serveur par fenêtre.
- **Contrat** : ajouter à l'API une version de contrat (par exemple `GET /api/version` → `{contract: 1}`) ; l'extension refuse un moteur de contrat incompatible. Les endpoints existants ne changent pas (LT01-02).
- **Webview** : interface dédiée et compacte (questionnaire, aperçu, diagnostics, validation), CSP `default-src 'none'` plus les ressources de l'extension, sans `connect-src`. Les composants v2 sans réseau (`editor.js`, `diagnostics.js`, `filetabs.js`) peuvent être réutilisés ; les appels passent par un adaptateur `postMessage`.
- **Intégration VS Code** : commandes de la palette (`Forge: Initialiser ce workspace`, `Forge: Comparer avec le workspace`), vue latérale, fichiers proposés ouverts dans des éditeurs virtuels en lecture, diff natif avec l'existant, diagnostics dans le panneau « Problèmes ».
- **Écriture** : uniquement par `/api/write/compare` puis `/api/write/apply`, avec le jeton, les décisions de conflit et la confirmation ; jamais d'écriture directe par l'API de fichiers de VS Code.
- **Réseau** : aucune requête implicite ; « Vérifier en ligne » et la recherche de skills restent des actions explicites.

## 6. Risques

| Risque | Effet | Mesure |
| --- | --- | --- |
| Écriture hors du workspace | Perte de données | `FORGE_WRITE_ROOT` = workspace ; refus côté serveur déjà testé ; tests E2E de l'extension |
| Autre processus local qui appelle l'API | Écriture non voulue | Déjà possible avec l'application ; à évaluer : jeton de session passé au serveur par l'extension (LT01-02) |
| Moteur et extension désynchronisés | Erreurs ou champs ignorés | Version de contrat vérifiée au démarrage |
| Python absent ou trop ancien | Extension inutilisable | Diagnostic explicite, lien vers `installer.sh` |
| Processus orphelin | Port occupé, ressources | Arrêt à la désactivation, port éphémère, test de cycle de vie |
| Webview compromise par un contenu de fichier | Exécution de script | `textContent` uniquement, CSP sans réseau ni script inline, tests de sécurité Webview |
| Double maintenance des interfaces | Coût | Composants v2 partagés ; l'extension ne réimplémente aucune règle |

## 7. Décisions à valider par le propriétaire

**Validées le 29/11/2026** : (1) option C ; (2) VSIX privé, Linux, sans Marketplace ; (3) version de contrat et jeton de session ; (5) Claude seul. Par défaut, en attendant une décision contraire : (4) Webview en sous-ensemble compact ; (6) version cible fixée à la livraison selon l'impact sur le contrat.

1. Option C (serveur enfant et extension mandataire) plutôt que A ou B.
2. Extension privée installée par VSIX, Linux uniquement, sans Marketplace.
3. Ajout d'une version de contrat à l'API locale et, à évaluer, d'un jeton de session.
4. Interface de la Webview : sous-ensemble compact (questionnaire, aperçu, diagnostics, validation), l'application restant complète.
5. Répartition : l'idée proposait Codex pour l'extension TypeScript et Claude pour le contrat moteur ; à confirmer, ou Claude seul.
6. Version cible : après v2.0.0 (v2.1.0 ou v3.0.0 selon l'impact sur le contrat). **Décidé le 18/12/2026 (demande du propriétaire de publier)** : l'extension est livrée avec v2.0.0, en VSIX 2.0.0 joint à la release. `main` contient déjà l'extension, et l'étiquetage d'un commit plus ancien aurait exclu les corrections d'accessibilité trouvées par la checklist Orca. Le contrat reste 1, avec un impact additif seulement (`GET /api/version` et jeton facultatif).

## 8. Cahier de tests (résumé)

- Contrat : version exposée, compatibilité, endpoints inchangés (tests serveur existants plus tests de version).
- Cycle de vie : démarrage, port éphémère, arrêt propre, redémarrage après erreur, Python absent.
- Parcours CU-1 à CU-6 dans VS Code (tests d'intégration `@vscode/test-electron`, sans réseau).
- Sécurité : CSP de la Webview, aucune requête réseau de la Webview, écriture impossible hors du workspace, refus sans confirmation.
- Accessibilité : thème de VS Code, clavier, lecteur d'écran sur la vue latérale.
- Non-régression : l'application web et sa CI restent inchangées.

## 9. Estimation

Le découpage de l'idée est conservé (24 j, soit 192 h de travail humain, plus 20 à 30 % de réserve). Ajustements dus au cadrage : LT01-02 inclut la version de contrat et l'éventuel jeton de session ; LT01-04 peut réutiliser les composants v2 sans réseau. Aucune réduction n'est appliquée avant mesure.
