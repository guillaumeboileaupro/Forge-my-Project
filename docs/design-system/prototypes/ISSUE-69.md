# Issue #69 — esthétique terminal rétro : audit, prototype et intégration

Étapes 1 et 2 (audit et prototype, PR #71), puis étape 3 : **intégration validée par le propriétaire le 02/12/2026**, direction et décisions de la section 4 adoptées telles quelles. La couche prototype `terminal-retro.css` et son test ont été retirés : ses règles sont désormais dans `docs/design-system/tokens.css`, `ui/v2/journey.css` et `ui/v2/shell.css`.

## 1. Audit

| Élément | Constat | Conséquence pour le style terminal |
| --- | --- | --- |
| Tokens (`docs/design-system/tokens.css`) | `--font-ui` sans empattement, `--font-mono` déjà défini ; `--radius-sm` 0,25 rem et `--radius-md` 0,5 rem ; palette clair/sombre aux contrastes vérifiés (E14) | Le style se règle presque entièrement par les tokens : police UI = mono, rayons à 0. La palette reste inchangée. |
| PR #68 (typographie) | Même idée : `--font-ui: var(--font-mono)` et JetBrains Mono en tête de `--font-mono`. La police n'est pas embarquée : elle n'est utilisée que si elle est installée sur le poste, sinon c'est Liberation ou DejaVu Mono. | Aucun doublon : le prototype applique la même règle de tokens, sans dépendre de JetBrains Mono. |
| CI de la PR #68 | Échec de `test_no_remote_assets_or_forbidden_ai_motifs` : le motif interdit `brain` était cherché comme sous-chaîne et attrapait « Jet**Brain**s ». | Faux positif corrigé ici : motifs en mots entiers, avec un test qui accepte « JetBrains Mono » et refuse toujours « brain », « néon », « sparkle ». |
| Embarquer JetBrains Mono | La CSP du serveur (`default-src 'none'`) bloque toute police chargée par `@font-face`. Il faudrait le fichier de police, sa licence OFL, une route statique et `font-src 'self'` dans la CSP. | Décision à prendre (section 4) : sans cela, la police système monospace suffit et ne coûte rien. |
| Composants v2 (`journey.css`, `shell.css`) | Les titres, boutons, statuts, diagnostics, l'arborescence, la progression et le rail ont des sélecteurs stables. | Le prototype n'ajoute que du CSS : aucun changement de DOM, de texte, de moteur ni d'interaction. |

## 2. Esthétique livrée (prototype de la PR #71, intégré)

- Police monospace partout, angles droits.
- Barre supérieure : invite `$` et curseur clignotant, coupé si l'utilisateur préfère moins de mouvement.
- Titres de panneaux en onglet ASCII `┌─[ étapes ]`, et titre d'étape précédé de `>`.
- Boutons d'action en commande `[ Étape suivante ]` ; bouton principal plein, avec une ombre décalée de 4 px.
- Étape courante marquée `▶`, et barre de progression en blocs.
- Cases et boutons radio carrés « pixel ». Ce sont toujours les éléments natifs, donc la sémantique et le clavier sont inchangés.
- Statuts en lignes de journal (`[ OK ]`, `[FAIL]`, `[ .. ]`) ; diagnostics `[ERREUR]`, `[AVERTISSEMENT]` avec une marge colorée.
- Arborescence façon `tree` (`├─`) ; icônes du rail nettes, aux traits carrés.

Ce qui ne change pas : couleurs (tokens E14), DOM, textes, moteur, API, questionnaire, validation, interactions, extension VS Code, interface `/v1`.

## 3. Vérification

Prototype (PR #71) : la recette E18a complète rejouée avec la couche appliquée. Après intégration (02/12/2026), la recette E18a standard (`tests/test_e2e_acceptance_firefox.py`, exécutée par la CI) porte directement sur la page livrée, et `tests/test_design_system.py` (`TerminalLookTests`) verrouille les tokens, les ornements, l'absence de police embarquée et la coupure des animations. Les 30 captures de la page intégrée sont identiques pixel par pixel à celles du prototype, hors curseur clignotant et heure de sauvegarde. Résultats locaux, Firefox 158 :

| Vérification | Résultat |
| --- | --- |
| Ordre de tabulation, focus visible à chaque arrêt | PASS |
| Résolutions 767 à 1920 px, ruptures, aucun défilement horizontal, cibles ≥ 36/44 px | PASS |
| Contrastes de chaque texte rendu, deux thèmes | PASS |
| Téléphone 360 px, thème sombre système | PASS |
| Budgets de performance | PASS. Le prototype coûte environ 6 ms sur le retour au grand fichier (68 ms contre 62 ms, moyenne de 3 mesures, budget 100 ms). Un pic isolé à plus de 100 ms a été vu une fois sur la machine locale. |
| Parcours au clavier seul jusqu'à l'écriture | Partie clavier PASS. L'étape d'écriture échoue en local parce que le dossier temporaire est dans le dépôt, que le moteur refuse par conception ; c'est le même échec sans le prototype. |

## 4. Décisions (validées le 02/12/2026 : option recommandée, telle quelle)

1. Direction générale (captures ci-dessous) : à valider ou à ajuster.
2. Curseur clignotant dans la barre supérieure : à garder ou à retirer.
3. Titres en minuscules (`┌─[ étapes ]`) ou casse d'origine.
4. Crochets autour des boutons d'action et ombre « pixel » du bouton principal.
5. JetBrains Mono embarquée (licence OFL, route statique et `font-src 'self'` dans la CSP) ou police monospace du système. **Retenu : police du système**, aucune police embarquée ni CSP modifiée.
6. Intégration dans `journey.css`, `shell.css` et les tokens, recette dans la CI : **faite**. Nouvelles captures à approuver par le propriétaire (E18 : toute modification visuelle demande de nouvelles captures).

## Captures (avant / après)

| Vue | Avant | Après |
| --- | --- | --- |
| Questionnaire, 1440 px, clair | `captures/avant-1440-light-questionnaire.png` | `captures/apres-1440-light-questionnaire.png` |
| Aperçu, 1280 px, clair | `captures/avant-1280-light-apercu.png` | `captures/apres-1280-light-apercu.png` |
| Atelier, 1440 px, sombre | `captures/avant-1440-dark-atelier.png` | `captures/apres-1440-dark-atelier.png` |
| Téléphone 360 px, sombre | `captures/avant-360-dark-questionnaire.png` | `captures/apres-360-dark-questionnaire.png` |

Les captures « après » montrent l'esthétique livrée. Régénérer les 30 captures de la page : `FORGE_E2E=1 FORGE_E2E_SCREENSHOTS=$PWD/.tmp-shots/int69 python3 -m unittest tests.test_e2e_acceptance_firefox`.

Mise à jour du 13/12/2026, après intégration de `main` (issue #75) :
- **Boutons** : les commandes entre crochets ne se coupent plus. Sur une colonne étroite, ce sont les boutons entiers qui passent à la ligne ; au format téléphone, les libellés gardent leur retour à la ligne, sur une seule rangée collante.
- **Captures de bureau** : les 3 captures « après » sont régénérées avec Firefox 162. Elles montrent aussi l'étape « Serveurs MCP », désormais proposée (serveur GitHub pertinent pour tout projet) ; les barres de défilement suivent le rendu de Firefox 162.
- **Capture téléphone** : régénérée ensuite, le même jour. Le test échouait en local parce que Firefox 162 exige la variable `MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1` pour l'accès système déjà demandé à geckodriver ; elle est désormais posée pour cette seule session de test.
