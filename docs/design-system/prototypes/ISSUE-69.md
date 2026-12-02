# Issue #69 — esthétique terminal rétro : audit et prototype

Étapes 1 et 2 de l'issue : audit et prototype. **Aucune refonte livrée** : la couche `terminal-retro.css` n'est chargée par aucune page. Elle attend la validation du propriétaire (étape 3).

## 1. Audit

| Élément | Constat | Conséquence pour le style terminal |
| --- | --- | --- |
| Tokens (`docs/design-system/tokens.css`) | `--font-ui` sans empattement, `--font-mono` déjà défini ; `--radius-sm` 0,25 rem et `--radius-md` 0,5 rem ; palette clair/sombre aux contrastes vérifiés (E14) | Le style se règle presque entièrement par les tokens : police UI = mono, rayons à 0. La palette reste inchangée. |
| PR #68 (typographie) | Même idée : `--font-ui: var(--font-mono)` et JetBrains Mono en tête de `--font-mono`. La police n'est pas embarquée : elle n'est utilisée que si elle est installée sur le poste, sinon c'est Liberation ou DejaVu Mono. | Aucun doublon : le prototype applique la même règle de tokens, sans dépendre de JetBrains Mono. |
| CI de la PR #68 | Échec de `test_no_remote_assets_or_forbidden_ai_motifs` : le motif interdit `brain` était cherché comme sous-chaîne et attrapait « Jet**Brain**s ». | Faux positif corrigé ici : motifs en mots entiers, avec un test qui accepte « JetBrains Mono » et refuse toujours « brain », « néon », « sparkle ». |
| Embarquer JetBrains Mono | La CSP du serveur (`default-src 'none'`) bloque toute police chargée par `@font-face`. Il faudrait le fichier de police, sa licence OFL, une route statique et `font-src 'self'` dans la CSP. | Décision à prendre (section 4) : sans cela, la police système monospace suffit et ne coûte rien. |
| Composants v2 (`journey.css`, `shell.css`) | Les titres, boutons, statuts, diagnostics, l'arborescence, la progression et le rail ont des sélecteurs stables. | Le prototype n'ajoute que du CSS : aucun changement de DOM, de texte, de moteur ni d'interaction. |

## 2. Prototype : `terminal-retro.css`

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

`tests/test_e2e_prototype_terminal_firefox.py` rejoue **toute la recette E18a** sur la vraie page avec la couche appliquée (CSSOM, CSP inchangée). Résultats locaux, Firefox 158 :

| Vérification | Résultat |
| --- | --- |
| Ordre de tabulation, focus visible à chaque arrêt | PASS |
| Résolutions 767 à 1920 px, ruptures, aucun défilement horizontal, cibles ≥ 36/44 px | PASS |
| Contrastes de chaque texte rendu, deux thèmes | PASS |
| Téléphone 360 px, thème sombre système | PASS |
| Budgets de performance | PASS. Le prototype coûte environ 6 ms sur le retour au grand fichier (68 ms contre 62 ms, moyenne de 3 mesures, budget 100 ms). Un pic isolé à plus de 100 ms a été vu une fois sur la machine locale. |
| Parcours au clavier seul jusqu'à l'écriture | Partie clavier PASS. L'étape d'écriture échoue en local parce que le dossier temporaire est dans le dépôt, que le moteur refuse par conception ; c'est le même échec sans le prototype. |

## 4. Décisions à valider par le propriétaire

1. Direction générale (captures ci-dessous) : à valider ou à ajuster.
2. Curseur clignotant dans la barre supérieure : à garder ou à retirer.
3. Titres en minuscules (`┌─[ étapes ]`) ou casse d'origine.
4. Crochets autour des boutons d'action et ombre « pixel » du bouton principal.
5. JetBrains Mono embarquée (licence OFL, route statique et `font-src 'self'` dans la CSP) ou police monospace du système.
6. Après validation : intégration dans `journey.css`, `shell.css` et les tokens, recette dans la CI, nouvelles captures à approuver (E18).

## Captures (avant / après)

| Vue | Avant | Après |
| --- | --- | --- |
| Questionnaire, 1440 px, clair | `captures/avant-1440-light-questionnaire.png` | `captures/apres-1440-light-questionnaire.png` |
| Aperçu, 1280 px, clair | `captures/avant-1280-light-apercu.png` | `captures/apres-1280-light-apercu.png` |
| Atelier, 1440 px, sombre | `captures/avant-1440-dark-atelier.png` | `captures/apres-1440-dark-atelier.png` |
| Téléphone 360 px, sombre | `captures/avant-360-dark-questionnaire.png` | `captures/apres-360-dark-questionnaire.png` |

Régénérer : `FORGE_E2E=1 FORGE_E2E_SCREENSHOTS=$PWD/.tmp-shots/proto69 python3 -m unittest tests.test_e2e_prototype_terminal_firefox`.
