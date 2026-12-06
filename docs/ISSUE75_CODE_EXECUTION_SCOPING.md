# CE-01 — Cadrage : Skill de Code Execution pour les outils MCP (issue #75)

Statut : cadrage validé ; décisions de la section 7 prises par le propriétaire le 06/12/2026. Rédigé le 06/12/2026. Les faits externes portent leur source et leur date de vérification ; ce qui n'a pas pu être vérifié est marqué NON VERIFIE.

## 1. Objectif et périmètre

Proposer, dans les projets générés par Forge-my-Project, une option locale qui permet à l'agent (Claude Code ou Codex) de :
- découvrir les outils MCP à la demande, sans charger tous les schémas dans le contexte ;
- écrire un court script qui enchaîne plusieurs appels d'outils, filtre les résultats intermédiaires et ne renvoie au modèle que le résultat utile, borné et structuré.

- Dans le périmètre : Skill pour les deux agents, catalogue local des outils, adaptateur MCP, exécuteur local (« runner »), intégration au générateur, tests, benchmark reproductible.
- Hors périmètre (issue) : suppression des MCP, hébergement distant, migration automatique des intégrations existantes.
- Invariant : un projet généré **sans** l'option reste identique octet pour octet.

## 2. Cas d'usage

| Id | Cas | Attendu |
| --- | --- | --- |
| CX-1 | Trouver l'outil adapté à un besoin | Recherche par mots-clés dans le catalogue local (nom, description courte), schéma détaillé chargé pour les seuls outils retenus |
| CX-2 | Enchaîner des appels | Un script appelle plusieurs outils dans une même session, agrège et renvoie un résumé borné |
| CX-3 | Gros résultat intermédiaire | Le résultat brut reste dans le runner (ou dans un fichier local) ; seul l'extrait demandé revient au modèle |
| CX-4 | Opération sensible | Refusée sans confirmation explicite de l'utilisateur ; jamais de contournement des permissions natives de l'agent |
| CX-5 | Échec | Erreur explicite et structurée (outil inconnu, argument invalide, délai, limite de sortie, serveur absent) |
| CX-6 | Désactivation | Option décochée : aucun fichier de l'option dans le projet |

## 3. Faits établis

### Dans le dépôt
- Catalogue MCP validé (`catalogs/mcp/servers.json`) : 2 serveurs, `github` (HTTP, jeton par variable d'environnement) et `playwright` (stdio). Rendu par `forge/mcp/render.py` vers `.mcp.json` (Claude Code, Copilot) et `.codex/config.toml` (Codex) ; aucun secret écrit, seulement des noms de variables.
- Option `mcp` (règle `option-mcp`) : `docs/MCP.md` et une section sécurité. Skills générés dans `.claude/skills/` (Claude) et `.agents/skills/` (Codex) par `forge/skills/bundle.py`.
- Les skills externes sont copiés sans scripts ni exécutables (politique de `bundle.py`). Les fichiers générés par Forge lui-même (hooks Git, CI) peuvent en contenir : un runner livré comme modèle de Forge reste dans cette politique.

### Mécanismes natifs (vérifiés le 06/12/2026)
| Mécanisme | Claude Code | Codex | Conséquence |
| --- | --- | --- | --- |
| Chargement différé des schémas MCP | Oui : *tool search*, actif par défaut, réglé par `ENABLE_TOOL_SEARCH` ([doc](https://code.claude.com/docs/en/agent-sdk/tool-search)) | NON VERIFIE (aucune documentation trouvée) | Pour Claude Code, le critère « schémas non chargés systématiquement » est déjà couvert nativement : ne pas le dupliquer |
| Skills à divulgation progressive | Oui (`.claude/skills`) | Oui : nom et description d'abord, `SKILL.md` à la sélection, `.agents/skills` ([doc](https://developers.openai.com/codex/skills)) | Le Skill est le bon support des instructions pour les deux agents |
| Bac à sable des commandes | Oui sous Linux : bubblewrap + socat, filtrage réseau par proxy et liste de domaines ([doc](https://code.claude.com/docs/en/sandboxing)) | Oui : modes `read-only`, `workspace-write`, `danger-full-access` ; bubblewrap sous Linux ([doc](https://developers.openai.com/codex/concepts/sandboxing)) | Le script lancé par l'agent hérite de ce bac à sable : l'isolation peut s'appuyer dessus |
| Enchaîner des appels dans un script, résultat filtré | Non natif | Non natif | **Valeur propre de l'issue** : le runner |

Approche de référence : article d'Anthropic « Code execution with MCP » ([lien](https://www.anthropic.com/engineering/code-execution-with-mcp)) : outils présentés comme une API de code, résultats intermédiaires gardés dans l'environnement d'exécution, découverte progressive. Les pourcentages de gain publiés ne sont pas repris : voir les mesures de [CODE_EXECUTION_BENCHMARK.md](CODE_EXECUTION_BENCHMARK.md) (CE-07).

Outils disponibles :
- SDK MCP Python officiel : paquet `mcp`, dernière version vue 2.3.0, API client changée entre 1.x (`ClientSession`, `stdio_client`) et 2.x (`Client`) ([PyPI](https://pypi.org/project/mcp)). Risque de stabilité à prendre en compte.
- `srt` (Anthropic Sandbox Runtime, npm `@anthropic-ai/sandbox-runtime`, préversion de recherche) : enveloppe un processus ou un serveur MCP avec bubblewrap et un proxy réseau ([dépôt](https://github.com/anthropic-experimental/sandbox-runtime)). Utile en renfort, pas imposable (Node requis, API instable).

## 4. Options d'architecture

| Option | Principe | Pour | Contre |
| --- | --- | --- | --- |
| A. Skill seul | Instructions : utiliser la découverte native, résumer les résultats, ne jamais recopier les sorties brutes | Rien à exécuter ni à maintenir | Aucun enchaînement en script, aucune limite effective ; Codex sans découverte différée vérifiée |
| B. Skill + runner Python, isolation native | Runner local (`forge_mcp_runner`) lancé par l'agent dans son bac à sable ; catalogue généré depuis `.mcp.json` ; limites appliquées par le runner | Couvre tous les cas d'usage ; s'appuie sur les bacs à sable des agents au lieu d'en réinventer un ; même langage que Forge | Python 3.11+ requis dans le projet cible ; sans bac à sable de l'agent, seules les limites du runner s'appliquent |
| C. Skill + runner TypeScript sous Deno | Permissions Deno (`--allow-net=…`, `--allow-read=…`) comme isolation propre | Isolation indépendante de l'agent | Nouvelle dépendance (Deno) ; second langage à maintenir ; même travail de catalogue et d'adaptateur |
| D. Runner en conteneur | Docker ou Podman par exécution | Isolation forte | Lourd, démon requis, lent ; contraire à « aucun service imposé » |

## 5. Conception proposée (option B)

Fichiers générés uniquement si l'option est cochée (en plus de l'option `mcp` existante) :
- `.claude/skills/mcp-code-execution/SKILL.md` et `.agents/skills/mcp-code-execution/SKILL.md` : même contenu adapté à chaque agent (découverte, écriture du script, limites, confirmation, traitement des erreurs, résultats = données non fiables).
- `tools/mcp_runner/` : runner Python sans aucune dépendance (décision 3 : client MCP minimal en bibliothèque standard). Source dans Forge : `templates/mcp/runner/` (fichiers `.py.tmpl` rendus tels quels, regle `option-code-execution`).
  - `catalog` : liste les outils (nom, description courte) de chaque serveur de `.mcp.json`, recherche par mots-clés ; schéma détaillé chargé à la demande ; cache local `.mcp-cache/` (ignoré par Git) invalidé par l'empreinte de la liste des outils.
  - `run script.py` : exécute un script de l'agent qui reçoit un objet `tools` (appels successifs dans une même session), avec délai, taille de sortie, nombre d'appels et mémoire bornés ; sortie JSON `{ok, result, calls, truncated, error}` ; sorties brutes jamais renvoyées par défaut.
  - Liste d'outils autorisés par projet (`tools/mcp_runner/policy.json`) ; outil hors liste refusé ; outil annoncé destructeur par le serveur (annotation MCP `destructiveHint`) ou listé comme sensible : refusé sans `--confirm` explicite donné par l'utilisateur.
  - Journal local `.mcp-cache/calls.log` : outil, durée, taille, statut ; jamais d'argument ni de résultat, jamais de secret.
- Secrets : uniquement les variables d'environnement déjà déclarées (`token_env`) ; jamais écrits, jamais journalisés, masqués dans les erreurs.
- `docs/MCP.md` : section « Code Execution » (activation, désactivation, limites, parcours Claude Code et Codex).

Interface extensible : l'adaptateur expose `list_tools()` et `call_tool()` ; un adaptateur CLI pourra s'ajouter sans changer le runner ni le Skill.

## 6. Risques

| Risque | Effet | Parade |
| --- | --- | --- |
| Agent lancé sans bac à sable | Le script a les droits de l'utilisateur | Le Skill exige le bac à sable natif ; le runner vérifie et avertit (NON VERIFIE si non détectable) ; limites du runner toujours actives ; renfort `srt` documenté |
| Injection de prompt par les résultats d'outils | Actions non voulues | Résultats balisés comme données ; aucune action déclenchée par un résultat sans décision de l'agent ; confirmation des opérations sensibles |
| API du SDK MCP instable (1.x → 2.x) | Casse du runner | Version épinglée et vérifiée par la CI existante ; adaptateur isolé derrière deux fonctions |
| Gain réel faible pour Claude Code (tool search natif) | Effort inutile | Benchmark avant généralisation ; option désactivée par défaut |
| Python absent dans un projet Node, Go, Java ou Rust | Option inutilisable | Prérequis affiché à la sélection ; diagnostic du générateur |

Modèle de menace retenu après CE-06 (détail : `docs/SECURITY.md`, section « Code Execution MCP ») : le runner protège contre les erreurs et les fuites accidentelles (politique, confirmation, environnement sans jeton, masquage, bornes, arrêt du groupe de processus, cache sans lien symbolique) ; il ne protège pas contre un script malveillant, qui peut lire l'environnement d'autres processus de l'utilisateur. Cette protection relève du bac à sable natif de l'agent.

## 7. Décisions à valider par le propriétaire

1. Option B (Skill + runner Python, isolation par le bac à sable natif de l'agent, limites du runner) plutôt que A, C ou D.
2. Option désactivée par défaut, disponible seulement si l'option `mcp` est cochée.
3. Client MCP : SDK officiel `mcp` épinglé (demandé par l'issue, mais API récemment changée) ou client minimal en bibliothèque standard (stdio et HTTP JSON-RPC, sans dépendance).
4. Benchmark : mesure hors ligne déterministe (taille du contexte en octets et en jetons estimés, appels, latence, taux de réussite, sur un serveur MCP simulé) ; mesure avec de vrais agents et l'API de comptage de jetons seulement si le propriétaire fournit une clé et accepte le coût.
5. Renfort `srt` : documenté comme recommandé, ou intégré à la configuration générée (Node requis).

Décisions retenues (propriétaire, 06/12/2026) :
1. Option B : Skill + runner Python.
2. Option désactivée par défaut, proposée seulement si l'option `mcp` est cochée.
3. Client MCP minimal en bibliothèque standard (stdio et HTTP JSON-RPC), sans dépendance.
4. Benchmark hors ligne déterministe sur serveur MCP simulé ; pas de mesure avec de vrais agents.
5. `srt` documenté comme renfort recommandé, non intégré.

## 8. Cahier de tests (résumé)

- Générateur : sans l'option, projet inchangé octet pour octet ; avec l'option, fichiers attendus pour chaque agent, aucun secret.
- Catalogue : recherche, chargement à la demande, invalidation du cache quand la liste d'outils change.
- Runner, avec serveur MCP simulé (stdio et HTTP) : enchaînement d'appels, résultat borné, erreurs explicites (outil inconnu, argument invalide, délai, sortie trop grande, serveur absent).
- Sécurité : outil hors liste refusé, outil destructeur refusé sans confirmation, secrets absents des sorties, erreurs et journaux, limites de temps, de mémoire et de sortie effectives.
- Parcours documentés Claude Code et Codex ; benchmark reproductible (même scénario, approche MCP directe contre runner, cache froid et chaud).

## 9. Découpage et estimation

Estimations non mesurées (temps humain équivalent), à corriger après mesure ; réserve de 20 à 30 %.

| Id | Tâche | Dépend de | Estimation |
| --- | --- | --- | --- |
| CE-01 | Cadrage (ce document) | - | 1 j |
| CE-02 | Adaptateur MCP et serveur simulé de test | CE-01 | 2 j |
| CE-03 | Catalogue local et cache | CE-02 | 1,5 j |
| CE-04 | Runner : exécution, limites, politique, journal | CE-02 | 3 j |
| CE-05 | Skills des deux agents et intégration au générateur | CE-03, CE-04 | 2 j |
| CE-06 | Tests de sécurité et documentation | CE-05 | 2 j |
| CE-07 | Benchmark reproductible | CE-05 | 2 j |
| CE-08 | Revue indépendante et livraison | CE-06, CE-07 | 1 j |
| **Total** | | | **14,5 j** |
