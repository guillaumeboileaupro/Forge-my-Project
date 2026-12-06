# CE-07 — Benchmark hors ligne du Code Execution MCP (issue #75)

Décision 4 du propriétaire (06/12/2026) : mesure hors ligne déterministe, sans vrai agent ni clé d'API.

## Méthode

Commande : `python3 scripts/benchmark_code_execution.py [--repeat 5] [--extra 60] [--json]`. Test associé : `tests/test_code_execution_benchmark.py`.

- Serveur : serveur MCP simulé `tests/fixtures/fake_mcp_server.py` en stdio, avec 65 outils (5 de test et 60 synthétiques au schéma de taille réaliste).
- Même tâche, même réponse attendue, quatre façons de l'obtenir :
  - **direct** : schémas de tous les outils, puis chaque appel et son résultat brut, dans le contexte de l'agent ;
  - **direct-differe** : idem, mais seuls les schémas des outils utilisés comptent. C'est une approximation du chargement différé natif de Claude Code (*tool search*) ;
  - **runner-froid** : recherche dans le catalogue, schéma du seul outil retenu, script, sortie bornée du runner. Le cache est vidé avant chaque mesure ;
  - **runner-chaud** : idem, avec le cache rempli.
- Mesures :
  - **octets ajoutés au contexte** : déterministes, vérifiés identiques d'une répétition à l'autre ; durées d'appel du runner ramenées à 0 ;
  - **jetons ESTIMÉS** : octets / 4. Aucun tokenizer n'est utilisé : c'est un ordre de grandeur seulement ;
  - **nombre d'appels d'outils** et **taux de réussite** : réponse exacte attendue ;
  - **latence médiane** : dépend de la machine.
- Non mesuré : les allers-retours du modèle. En approche directe, chaque appel demande en pratique un tour de modèle, alors qu'un script en fait plusieurs en un seul tour. La latence et le coût réels d'un agent ne sont donc pas représentés ici.

## Résultats (06/12/2026, Linux x86_64, 12 cœurs, Python 3.12.13, 5 répétitions)

| Scenario | Mode | Octets de contexte | Jetons estimes | Appels | Reussite | Latence mediane (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| S1-gros-resultat | direct | 281884 | 70471 | 1 | 100 % | 342.2 |
| S1-gros-resultat | direct-differe | 237874 | 59469 | 1 | 100 % | 342.2 |
| S1-gros-resultat | runner-froid | 627 | 157 | 1 | 100 % | 765.9 |
| S1-gros-resultat | runner-chaud | 627 | 157 | 1 | 100 % | 423.6 |
| S2-enchainement | direct | 79577 | 19895 | 7 | 100 % | 312.2 |
| S2-enchainement | direct-differe | 35750 | 8938 | 7 | 100 % | 312.2 |
| S2-enchainement | runner-froid | 1216 | 304 | 7 | 100 % | 690.4 |
| S2-enchainement | runner-chaud | 1216 | 304 | 7 | 100 % | 438.3 |
| S3-appel-unique-court | direct | 44297 | 11075 | 1 | 100 % | 266.1 |
| S3-appel-unique-court | direct-differe | 276 | 69 | 1 | 100 % | 266.1 |
| S3-appel-unique-court | runner-froid | 482 | 121 | 1 | 100 % | 659.8 |
| S3-appel-unique-court | runner-chaud | 482 | 121 | 1 | 100 % | 446.3 |

Scénarios :
- **S1** : compter 2 000 éléments et donner le nom du dernier.
- **S2** : lister 300 éléments, filtrer les multiples de 50 et faire un `echo` de chacun (7 appels).
- **S3** : un seul `echo` court.

## Lecture

- **Gros résultats et enchaînements** : le contexte est divisé par environ 380 en S1 et 29 en S2 par rapport au chargement différé seul. Le gain vient des résultats intermédiaires, qui restent dans le runner. C'est l'apport propre de l'issue.
- **Chargement des schémas** : il pèse 44 Ko pour 65 outils (S3, direct). Claude Code l'évite déjà nativement ; le runner apporte un gain comparable à Codex, pour lequel le chargement différé natif est NON VÉRIFIÉ.
- **Appel unique et court** : le runner est **moins bon** que le chargement différé natif (482 octets contre 276). Le skill le dit : pour un appel court, utiliser l'outil MCP natif.
- **Latence** : à cache chaud, le runner ajoute de 0,1 à 0,2 s par exécution (lancement du processus enfant et connexion au serveur) ; à cache froid, environ 0,3 s de plus. Cela est à mettre en regard des tours de modèle économisés, non mesurés ici.
- **Appels** : chaque approche fait le même nombre d'appels d'outils, avec 100 % de réussite partout.

## Limites

- Le serveur est simulé : la taille des schémas et des résultats des vrais serveurs (GitHub, Playwright) n'est pas mesurée (NON VÉRIFIÉ).
- Les jetons sont estimés (octets / 4) et non comptés.
- La latence vient d'une seule machine.
