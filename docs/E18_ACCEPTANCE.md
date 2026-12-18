# Recette E18 — parcours v2 et bascule

Recette globale de `/v2/parcours` avec la coque (E15), l'atelier (E17) et la parité (E18b), avant la bascule. L'interface actuelle (`/`) reste la référence et l'entrée par défaut tant que le propriétaire n'a pas validé la bascule.

Statuts : **PASS** = vérifié par un test automatisé exécuté en CI ; **EN ATTENTE** = action ou décision du propriétaire ; **À FAIRE** = travail restant.

## Conditions de bascule (docs/UI_V2_CONTRACTS.md, « Gates avant bascule »)

| Condition | Preuve | Statut |
| --- | --- | --- |
| Parité de parcours | Matrice ci-dessous ; `tests/test_e2e_parity_firefox.py` (9 tests) | PASS |
| Tests serveur/JS | Suite `python3 -m unittest discover -s tests` (job `python`) ; contrats statiques `tests/test_journey_v2.py` | PASS |
| Firefox | Étape Firefox du job `python` : v1, parcours, éditeur, coque, atelier, recette, parité | PASS |
| Clavier | `test_whole_journey_with_the_keyboard_only`, ordre de tabulation, palette, onglets, séparateurs (E15, E17, E18a) | PASS |
| Deux thèmes | Thème forcé et thème système sombre, contrastes rendus (E18a) | PASS |
| Cinq résolutions | 360 (zoom), 768, 1280, 1440, 1920 et ruptures 767/1199/1200 (E18a, E15) | PASS |
| Contrastes | Chaque texte visible, deux thèmes, 4,5:1 ou 3:1 (E18a) | PASS |
| Budgets mesurés | Lignes `E18A-BUDGET` du journal CI ; dernières valeurs locales : premier rendu 144 ms, aperçu 404 ms, interactions ≤ 66 ms | PASS (machine de référence à fixer) |
| Captures approuvées | 30 captures du 26/11/2026, approuvées par le propriétaire le 28/11/2026 | PASS (approbation du propriétaire) |
| Lecteur d'écran | Pré-audit automatique (`tests/test_e2e_a11y_firefox.py`) : PASS. Checklist jouée avec Orca 42 réel (`tests/test_e2e_orca.py`, 18/12/2026, 3 exécutions sur 3) : 12 points PASS, 2 points limités par Orca 42 (7, 8), écriture du point 14 non jouée en local ; 7 défauts trouvés et corrigés. Pas d'écoute humaine | PASS avec réserves (Orca automatisé) |
| CI verte | Dernières exécutions de `main` | PASS |
| Absence de P0/P1 | Revue indépendante par un agent de revue distinct (lecture seule) sur `main` au commit 5e1b00e, le 29/11/2026 : APPROVED, aucun P0/P1, 3 P3 corrigés et testés ; remarques P1 des revues automatiques traitées (PR #55) ou non applicables (commits inexistants ou historiques). Pas de revue humaine | PASS (revue par agent) |

## Parité avec l'interface actuelle

| Fonction de `/` (ui/js/app.js) | Dans `/v2/parcours` | Preuve |
| --- | --- | --- |
| Questionnaire conditionnel, versions, agents, sécurité, MCP | Étapes 1 à 6 | `test_e2e_journey_firefox.py` |
| Brouillon automatique et restauration | Section « Réponses » (même clé, revalidé par le serveur) | `test_draft_is_saved_restored_reset_and_an_incompatible_one_ignored`, `test_unfinished_first_step_survives_a_reload` |
| Export et import JSON | Section « Réponses » | `test_export_then_import` |
| Réinitialisation | Section « Réponses » (confirmée) | `test_draft_is_saved_restored_reset_and_an_incompatible_one_ignored` |
| Profils prédéfinis et personnels | Section « Réponses » | `test_profiles_lifecycle` |
| Architecture manuelle et suggestion | Étape Projet | `test_manual_architecture_and_local_suggestion` |
| Skills externes (recherche, approbation, vérification) | Étape 7 | `test_external_skills_search_approval_verification_and_online_check` |
| Vérification en ligne (packages, skills) | « Vérifier en ligne » | même test ; `test_online_check_can_be_retried_after_a_failure` |
| Aperçu et édition des fichiers | Arborescence, diagramme, éditeur à onglets | `test_e2e_editor_firefox.py`, `test_e2e_workbench_firefox.py` |
| Contrôles NON VERIFIE à confirmer | Validation et écriture | `test_unverified_needs_confirmation_and_critical_blocks` |
| Archive ZIP | « Télécharger l'archive ZIP » | `test_archive_after_validation` |
| Écriture locale (comparaison, conflits, fusion) | Validation et écriture | `test_validate_compare_write_then_conflict_kept`, parcours clavier |
| Protection de branche GitHub | Section dédiée | `test_branch_protection_command_is_prepared_never_applied` |
| Formulaire historique `/legacy` | Lien conservé dans l'interface actuelle | inchangé |

Différence assumée : la v2 calcule l'aperçu automatiquement (hors ligne) et ne lance le réseau que sur « Vérifier en ligne » ; l'interface actuelle n'avait qu'un bouton « Vérifier la configuration ».

## Captures à approuver

30 captures générées le 26/11/2026 par la recette Firefox (5 largeurs × 2 thèmes × questionnaire, aperçu, atelier), coque, atelier et parité compris. Elles ne sont pas versionnées. Pour les régénérer dans un dossier ignoré du dépôt :

```
mkdir -p .tmp-shots/e18
FORGE_E2E=1 FORGE_E2E_SCREENSHOTS=$PWD/.tmp-shots/e18 python3 -m unittest \
  tests.test_e2e_acceptance_firefox.FirefoxAcceptanceTests.test_reference_resolutions_and_breakpoints \
  tests.test_e2e_acceptance_firefox.FirefoxPhoneDarkTests
```

Approuvées par le propriétaire le 28/11/2026, sans défaut signalé. Toute modification visuelle ultérieure de la v2 avant la bascule demande de nouvelles captures.

Style terminal (issue #69) : PR #74 fusionnée à la demande du propriétaire le 13/12/2026, captures de bureau à jour. La capture téléphone a été régénérée après cette fusion (voir `docs/design-system/prototypes/ISSUE-69.md`).

## Checklist lecteur d'écran (Orca, Firefox)

Orca est installé sur le poste du propriétaire ; aucun lecteur d'écran n'est disponible en CI. La checklist est jouée automatiquement par `tests/test_e2e_orca.py` (voir « Résultat » ci-dessous) ; un passage à l'écoute reste possible avec la procédure manuelle. Le pré-audit automatique vérifie déjà, dans sept états du parcours (questionnaire, plan, atelier avec recherche, profils et protection ouverts, validation et comparaison, palette, skills), que chaque contrôle visible a un nom accessible et qu'aucune référence ARIA n'est cassée ; la checklist vérifie ce qu'il ne voit pas (annonces, ordre, comportement). Lancer `python3 server.py`, ouvrir `/v2/parcours` dans Firefox, activer Orca (`Super+Alt+S`) et cocher chaque point. Un point en échec est noté avec l'annonce entendue.

1. Le titre de la page et le lien « Aller au questionnaire » sont annoncés ; le lien amène au questionnaire.
2. Les boutons du rail annoncent leur nom (« Panneau Étapes »…) et leur état pressé.
3. La barre de progression annonce « n étape(s) complète(s) sur m ».
4. Chaque étape annonce son titre au changement d'étape ; les cases et boutons radio annoncent libellé et état.
5. Le retrait d'une réponse devenue invalide est annoncé (zone d'état de l'étape).
6. Les mises à jour de l'aperçu (« Aperçu à jour… », « Aperçu périmé… ») sont annoncées sans voler le focus.
7. Les onglets Plan/Résumé et les onglets de fichiers annoncent « onglet, sélectionné, n sur m » ; flèches et Entrée fonctionnent.
8. Les séparateurs annoncent leur valeur et la changent aux flèches.
9. La palette (`Ctrl+K`) annonce la liste et l'option active ; Échap rend le focus au déclencheur.
10. L'éditeur annonce le chemin du fichier et l'état modifié ; la recherche annonce le nombre de résultats.
11. Les diagnostics annoncent leur gravité ; « Aller à » amène au champ concerné.
12. La section « Réponses » annonce la sauvegarde automatique et les erreurs d'import (alerte).
13. Les skills annoncent « source reconnue / non reconnue » et la décision prise.
14. La validation, la comparaison et l'écriture annoncent chaque résultat ; la confirmation d'écriture est lisible avant validation.

### Résultat du 18/12/2026 (Orca 42 réel, automatisé)

Commande : `FORGE_E2E=1 FORGE_ORCA=1 python3 -m unittest tests.test_e2e_orca` (Orca, Xvfb, xdotool, at-spi2-core, geckodriver). Orca, Firefox et le bus d'accessibilité tournent dans un écran virtuel et sur un bus privés ; Orca a sa parole active mais aucun serveur de synthèse (rien n'est joué) ; ses annonces sont relues dans son journal (`SPEECH OUTPUT`). Les touches de l'application passent par WebDriver (comme en mode focus) ; la lecture ligne à ligne d'Orca par le clavier X. Ce n'est pas une écoute humaine. 3 exécutions consécutives réussies.

| Point | Annonce relevée (extrait) | Statut |
| --- | --- | --- |
| 1 | « Forge-my-Project document web » ; « Aller au questionnaire lien » ; activé : « étape 1 : projet » | PASS |
| 2 | « Panneau Étapes bouton à deux états pressé », puis « non pressé » / « pressé » | PASS |
| 3 | « 2 étape(s) complète(s) sur 5 applicable(s) » (lecture ligne à ligne) | PASS |
| 4 | « étape 2 : langages et environnement en-tête niveau 2 » ; « outil en ligne de commande, non sélectionné bouton radio » ; « Python case à cocher cochée » | PASS |
| 5 | « Retiré car la condition n'est plus remplie : pytest. » | PASS après correction |
| 6 | « Aperçu à jour : 25 fichier(s), 6 règle(s). », « Aperçu périmé : mise à jour après la saisie. » ; le focus reste sur la case | PASS |
| 7 | « Plan onglet de page », flèche droite : « Résumé onglet de page » | PARTIEL : Orca 42 n'énonce ni « sélectionné » ni « n sur m » avec ses réglages par défaut (`aria-selected` et la liste d'onglets sont exposés) |
| 8 | « séparateur vertical Largeur du panneau Étapes » | PARTIEL : Orca 42 ne lit pas la valeur d'un séparateur ; `aria-valuenow` et `aria-valuetext` (« N pixels ») sont exposés et changent aux flèches |
| 9 | « Commandes disponibles Liste à 18 éléments », option active, puis Échap : « Commandes bouton » | PASS |
| 10 | « pyproject.toml Ligne 1, colonne 1 · 36 ligne(s) · TOML » ; après saisie « … · modifié » ; recherche « 1 sur 19 » | PASS après correction |
| 11 | « Aller à : description bouton, [AVERTISSEMENT] Description vide… » ; Entrée : « Description (facultative) zone de saisie » | PASS après correction |
| 12 | « Réponses sauvegardées automatiquement à … » ; « Import refusé : le fichier n'est pas un JSON valide. » | PASS après correction |
| 13 | « Approuver webapp-testing bouton, source reconnue, En attente de décision » ; « Skill « webapp-testing » approuvé au commit … » ; « … refusé : il ne sera pas copié. » | PASS après correction |
| 14 | « Contenus validés : comparer avec la destination… » (focus rendu au bouton) ; « Comparaison refusée : Destination interdite… » | PARTIEL : destination locale dans le dépôt, refusée par conception ; confirmation et écriture NON VERIFIE en local |

Défauts trouvés et corrigés (interface v2) :
- l'avis d'étape (point 5) et la sauvegarde automatique (point 12) changeaient pendant le nouveau rendu de l'étape ; Orca 42 purge sa file d'événements lors de cet afflux et les perdait. Ils s'affichent toujours tout de suite et sont annoncés 500 ms plus tard par une zone dédiée (`announceLater`, journey.js) ;
- les zones d'état n'étaient lues qu'en partie (Firefox ne transmet que le texte modifié) : `aria-atomic="true"` explicite (implicite selon ARIA pour `status` et `alert`, non exposé par Firefox) ;
- l'erreur d'import n'était jamais annoncée : l'alerte vide était masquée par `display: none`, donc absente de l'arbre d'accessibilité ; les zones vides sont désormais hors du flux mais présentes (même règle pour `#skills-status` et `#gh-status`) ;
- l'éditeur n'annonçait pas l'état modifié : le statut décrivant la zone de saisie se termine par « · modifié » ;
- le bouton « Aller à » d'un diagnostic n'annonçait pas sa gravité : gravité et message en description ;
- les boutons Approuver et Refuser d'un skill n'annonçaient ni la provenance ni la décision : description ajoutée ;
- après « Valider les fichiers », le focus retombait sur le document (bouton désactivé pendant l'appel) : il est rendu au bouton d'origine.

## Bascule (après approbation uniquement)

Préparée le 28/11/2026 à la demande du propriétaire, avant la checklist Orca, dans une PR distincte qui n'est fusionnée qu'après sa validation :
- `/` sert le parcours v2 (titre `Forge-my-Project`, reconnu par `start.py`) ; `/v2/parcours` reste un alias ;
- l'interface précédente, inchangée, reste sur `/v1` pendant au moins une version mineure, avec un lien vers la nouvelle ; `/legacy` inchangé ;
- le brouillon, les profils, l'export JSON et l'API locale ne changent pas (même clé, mêmes endpoints) ;
- entrée « Modifie » au changelog (v2.0.0, docs/RELEASES.md), avec la migration des favoris.

Preuves : `test_root_serves_the_v2_journey_and_v1_stays_on_its_route` (routes, titre, liens), `test_root_opens_the_v2_journey_and_links_both_ways` (Firefox) ; tests v1 rejoués sur `/v1`.
