# Changelog

Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Versions : [SemVer](https://semver.org/lang/fr/). Politique : docs/MAINTENANCE.md. Tags : `vX.Y.Z` annotes sur main, jamais deplaces.

## [Unreleased]

## [2.0.0] - 2026-12-18

Tag `v2.0.0` sur le commit de release de main. Jalon v2.0.0 de docs/RELEASES.md (E10 a E18, avec E06 deja livre en v1.1.0), plus l'extension VS Code (LT01, VSIX 2.0.0 joint a la release) et le Code Execution MCP (issue #75).

### Ajoute
- Recette lecteur d'ecran automatisee avec Orca reel (`tests/test_e2e_orca.py`, FORGE_E2E=1 et FORGE_ORCA=1) : ecran virtuel, bus d'accessibilite et Orca muet prives, annonces relues dans le journal d'Orca ; resultat point par point dans docs/E18_ACCEPTANCE.md.
- Benchmark hors ligne du Code Execution MCP (CE-07, issue #75, scripts/benchmark_code_execution.py, docs/CODE_EXECUTION_BENCHMARK.md) : quatre approches (direct, direct avec schemas differes, runner a cache froid et chaud) sur le serveur simule ; octets de contexte deterministes, jetons estimes, appels, reussite, latence. Contexte divise par environ 380 (gros resultat) et 29 (enchainement) face au chargement differe seul ; runner moins bon pour un appel unique court.
- Option Code Execution MCP dans les projets generes (CE-05, issue #75) : option `code_execution`, desactivee par defaut et refusee sans serveur MCP choisi ; regles `option-code-execution`, `code-execution-claude` et `code-execution-codex` (runner `tools/mcp_runner/`, configuration `servers.json` propre au runner, politique `policy.json` limitee aux serveurs choisis, skill `mcp-code-execution` pour Claude Code et Codex, section de docs/MCP.md, exclusion Ruff du runner) ; case a cocher dans le parcours v2. Sans l'option, les fichiers generes sont inchanges.
- Catalogue local et runner de Code Execution MCP (CE-03 et CE-04, issue #75, templates/mcp/runner/) : recherche d'outils par mots-cles avec schema charge a la demande et cache `.mcp-cache/` invalide par configuration, age ou empreinte de la liste d'outils ; execution d'un script d'enchainement dans un processus enfant sans secret, sortie JSON bornee `{ok, result, truncated, calls, error}`, limites de temps, d'appels, de sortie et de memoire, politique `policy.json` (liste d'outils autorises, confirmation `--confirm` pour tout outil non annonce en lecture seule ou liste sensible), journal sans argument ni resultat, secrets masques. Pas encore branche au generateur (CE-05).
- Client MCP minimal du runner de Code Execution (CE-02, issue #75, templates/mcp/runner/forge_mcp_runner/client.py) : bibliotheque standard seule, transports stdio et HTTP (JSON et SSE, session), decouverte paginee, appels enchaines dans une session, erreurs typees (delai, taille, serveur absent, secret manquant), jetons jamais ecrits ni affiches ; serveur MCP simule pour les tests (tests/fixtures/fake_mcp_server.py). Pas encore branche au generateur (CE-05).
- Cadrage du Skill de Code Execution pour les outils MCP (CE-01, issue #75, docs/ISSUE75_CODE_EXECUTION_SCOPING.md) : mecanismes natifs de Claude Code et Codex, options, conception proposee, risques et decisions a valider ; aucun code.
- Livraison de l'extension VS Code testee sur le VSIX installe dans un profil isole (`node vscode/e2e/launch.js --vsix`) ; guide d'installation, de mise a jour, de desinstallation et de depannage dans `vscode/README.md` (LT01-08).
- Recette de l'extension dans VS Code reel sans dependance npm (VS Code installe, ecran virtuel, profil isole dans le depot) : activation, commandes, vue, moteur, apercu en lecture seule (LT01-07).
- Extension VS Code : controles en ligne explicites, skills externes (recherche, approbation apres examen, verification) et preparation de la commande de protection de branche, a parite avec l'application (LT01-06).
- Extension VS Code : apercu des fichiers en lecture seule, diff avec le workspace, comparaison, decisions de conflit et ecriture dans le workspace apres confirmation modale ; destination imposee par l'extension (LT01-05).
- Extension VS Code : vue laterale avec questionnaire compact, apercu du plan et diagnostics, sans acces reseau dans la vue integree ; seules les routes en lecture sont relayees au moteur (LT01-04).
- Squelette de l'extension VS Code privee (`vscode/`, JavaScript sans dependance npm) : moteur lance en processus enfant avec port libre, jeton de session et ecriture limitee au workspace, commandes Demarrer, Arreter et Etat ; VSIX reproductible par `scripts/build_vsix.py` (LT01-03).
- API locale : version du contrat (`GET /api/version`), jeton de session facultatif `FORGE_SESSION_TOKEN` exige en `X-Forge-Token` quand il est defini, et `server.py --port 0` qui annonce le port choisi ; base de l'extension VS Code (LT01-02).
- Cadrage de l'extension VS Code (LT01-01, docs/LT01_VSCODE_SCOPING.md) : cas d'usage, options d'architecture, recommandation, risques et decisions a valider ; aucun code d'extension.
- Pre-audit d'accessibilite du parcours dans Firefox : nom accessible de chaque controle visible (calcule par Firefox), references ARIA et identifiants uniques, dans sept etats du parcours ; execute par la CI (E18).
- Rapport de recette E18 (docs/E18_ACCEPTANCE.md) : conditions de bascule et preuves, matrice de parite, checklist lecteur d'ecran Orca, regeneration des captures ; bascule non appliquee.
- Parite du parcours v2 avec l'interface actuelle : brouillon automatique partage avec l'interface actuelle et revalide par le serveur, export/import JSON, reinitialisation, profils predefinis et personnels, architecture manuelle et suggestion locale, etape Skills externes (recherche, approbation, verification), controles en ligne explicites, archive ZIP et assistant de protection de branche ; memes endpoints et formats (E18b).
- Atelier du parcours v2 integre a la coque : panneaux Editeur et Diagnostics masquables et redimensionnables, onglets des fichiers ouverts (clavier, fermeture, marque de modification) et commandes de l'editeur dans la palette (E17).
- Coque du parcours v2 : rail, panneaux Etapes et Apercu masquables, deplacables et redimensionnables au clavier et a la souris, theme systeme/clair/sombre, densite compacte, onglets Plan/Resume, palette de commandes `Ctrl+K` et reinitialisation de la disposition ; preferences locales versionnees sans donnee projet (E15).
- Outil de nettoyage prudent des worktrees apres fusion `scripts/worktree_cleanup.py` : simulation par defaut, `--apply` pour executer ; refuse le worktree principal ou actif, verrouille, absent, avec operation en cours, fichier modifie, non suivi ou ignore, ou commits non integres ; `git worktree remove` et `git branch -d` uniquement, jamais de force ni de branche distante (Q15).
- Verification statique des API utilisees par les projets generes : imports Python et JavaScript/TypeScript, sous-chemins, exports nommes et par defaut, modules des bibliotheques Python ; PASS prouve, FAIL demontre (bloquant) ou NON VERIFIE, hors ligne et en ligne a partir des archives officielles verifiees par empreinte (E11).
- Recette progressive automatisee du parcours v2 dans Firefox : clavier seul, ordre et visibilite du focus, cibles, resolutions de reference (360 a 1920 px), contrastes rendus des deux themes, budgets de performance mesures, aucune erreur JavaScript ni ressource bloquee ; rapport docs/E18A_ACCEPTANCE.md (E18a).
- Parcours v2 : editeur leger (coloration, numeros de ligne, recherche/remplacement, retablissement), panneau diagnostics filtrable avec navigation vers le champ ou le fichier, et flux securises existants (validation, comparaison, conflits, confirmation NON VERIFIE, ecriture) ; aucun endpoint modifie (E17a).
- Preversion du parcours v2 sur `/v2/parcours` : questionnaire progressif et conditionnel issu du catalogue, apercu differe du plan, arborescence et diagramme technologies -> regles -> fichiers synchronises ; champ `graph` de `/api/plan`. L'interface actuelle est inchangee (E16).
- Piles Rust (Cargo, rustfmt, Clippy), Go (go test, go vet, gofmt) et Java (Maven, JUnit Jupiter, ecosysteme Maven verifie sur Maven Central), avec actions setup-go et setup-java epinglees et trois profils predefinis executes par la CI ; catalogue et regles personnels locaux, valides, bornes et jamais executes (E13).
- Recherche de skills : cache a expiration des candidats (1 h par defaut, option « Relancer sans le cache »), recherches paralleles a ordre deterministe, classement total (nom prioritaire sur la description) et reverification de la branche amont avant copie, signalee par avertissement (E12).
- Design system de l'interface v2 : identité issue du logo officiel, tokens clair/sombre, composants accessibles, six maquettes statiques consultables et contrats UI/moteur pour E15 et E16 (E14, PR #39).
- Reprise E14 : cuivre exact du logo en remplissage (texte encre 4.76:1) et cuivres derives de meme teinte pour le texte et les indicateurs, page de composants de reference (rail, navigation, onglets ARIA, poignee, palette de commandes, tiroir, etats) et palette de commandes interactive dans les maquettes.

### Modifie
- Parcours v2 : esthetique terminal sobre avec une touche retro 8 bits (police monospace du systeme, angles droits, invite `$` et curseur, titres en onglet ASCII, boutons en commande, statuts en lignes de journal, arborescence facon `tree`) ; couleurs, contenu, moteur et interactions inchanges, animations coupees si moins de mouvement est demande (issue #69).
- Bascule de l'interface (MAJEUR, v2.0.0) : `/` sert le nouveau parcours (coque, atelier, parite complete) ; l'interface precedente reste disponible sur `/v1` pendant la transition et `/v2/parcours` reste un alias. Migration : remplacer les favoris de `/` par `/v1` pour conserver l'ancienne interface ; le brouillon, les profils, l'export JSON et l'API locale sont inchanges (E18).

### Corrige
- Lecteur d'ecran (parcours v2, checklist Orca E18) : avis d'etape et sauvegarde automatique annonces apres le nouveau rendu de l'etape (Orca les perdait dans l'afflux d'evenements) ; zones d'etat lues en entier (`aria-atomic`) ; erreur d'import annoncee (alerte vide retiree de l'arbre d'accessibilite par `display: none`) ; etat « modifie » de l'editeur, gravite des diagnostics, provenance et decision des skills annonces avec leurs boutons ; focus rendu au bouton apres un appel au serveur (« Valider les fichiers »).
- Recette Firefox au format telephone : compatible avec les versions de Firefox qui exigent `MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1` (variable limitee a cette session de test).
- Parcours v2 : le serveur MCP GitHub, pertinent pour tout type de projet (liste de types vide), n'etait jamais propose ; il l'est comme dans l'interface precedente.
- Verification statique des API : un module Python genere a cote du script qui l'importe (runner MCP) est reconnu comme module du projet au lieu d'etre signale comme dependance non declaree.
- Extension VS Code : un arret ou un changement de workspace pendant le demarrage du moteur ne peut plus laisser l'ancien workspace comme destination d'ecriture ; la destination vient toujours du moteur effectivement utilise (LT01-08).
- Revue independante (aucun P0/P1) : les onglets de fichiers restent atteignables au clavier quand aucun n'est actif ; une reponse d'apercu envoyee avant la derniere saisie n'est plus appliquee ; le nettoyage des worktrees conserve ceux qui ont des fichiers assume-unchanged ou skip-worktree, dont les modifications echappent a `git status` (E18).
- Parcours v2 : heure de la sauvegarde automatique affichee au format francais (24 h) quelle que soit la langue du navigateur.
- Nettoyage des worktrees : un worktree hors de la racine du depot n'est retire que si son chemin exact est autorise (`--allow-external`), et chaque candidat est reinspecte juste avant sa suppression (HEAD, branche, verrou, operation, fichiers y compris ignores) ; un fichier `.env` cree apres l'inspection n'est plus supprime (revue de la PR #47).
- Parcours v2 : un brouillon sans type de projet choisi n'est plus rejete au rechargement ; la verification en ligne peut etre relancee apres un echec ; la couche coloree de l'editeur garde la largeur du document entier, le texte reste sous le curseur apres un defilement horizontal (revues des PR #53 et #45).
- Parcours v2 : logo invisible (image bloquee par la CSP, desormais en SVG inline), contraste du sous-titre en theme sombre, barres de defilement claires en theme sombre, champ focalise masque par la barre d'actions collante a 360 px, cibles de 32 px relevees a 36/44 px, et editeur sous le budget de 100 ms sur un fichier de 2 000 lignes (rendu des seules lignes visibles, remplacement en une copie) (E18a).

### Securite
- Exception d'audit npm GHSA-fc5q-39xc-vjpf (picomatch) retiree apres son expiration du 2026-12-17 : l'avis a ete retire par GitHub le 2026-11-18 et la base d'avis npm ne le signale plus. Le registre des exceptions est vide ; la passerelle des projets generes bloque de nouveau tout avis de severite >= seuil. Les tests de la passerelle utilisent une exception de test datee depuis le jour courant.
- Auto-revue CE-08 du runner de Code Execution MCP (issue #75) : le client HTTP suivait une redirection 302 en renvoyant l'en-tete `Authorization` (jeton) a la cible, et acceptait en HTTP clair des hotes qui ne faisaient que commencer par `localhost` ou `127.0.0.1` ; redirections desormais refusees et boucle locale verifiee sur le nom d'hote exact. Un processus lance par le script dans sa propre session heritait du canal du protocole (blocage du runner, lecture des reponses) : canal sur descripteurs non heritables. Un message JSON non objet faisait planter le runner ; la liste des appels s'accumulait d'une execution a l'autre.
- Runner de Code Execution MCP (CE-06, issue #75) : un processus lance en arriere-plan par le script survivait au runner et le bloquait pendant toute sa duree ; le script et ses processus sont desormais arretes ensemble (groupe de session POSIX). Le cache et le journal `.mcp-cache/` ne suivent plus de lien symbolique (ecriture detournee hors du projet). Tests de scripts hostiles `tests/test_mcp_runner_security.py` et modele de menace documente (docs/SECURITY.md, docs/MCP.md genere, skill).
- Semgrep 1.184.0 avec regles locales versionnees pour Forge et les projets generes (aucune regle telechargee, aucune telemetrie), et passerelle qui refuse un resultat bloquant, un rapport invalide ou une analyse incomplete ou vide (E10).
- Analyse de l'image conteneur avec Trivy 0.76.2 (empreinte verifiee) des projets Docker des qu'un Dockerfile existe, bloquante en `high`/`critical` (`medium` en hardened), sans ignorer les vulnerabilites non corrigees ; NON VERIFIE sans Dockerfile (E10).

Limites connues : protection de branche de main toujours a appliquer par le proprietaire (commande preparee par l'assistant E09) ; lecteur d'ecran verifie par la checklist Orca automatisee, sans ecoute humaine (onglets et separateurs : ni etat selectionne, ni position, ni valeur annonces par Orca 42 ; ecriture du point 14 non jouee en local) ; interface precedente conservee sur `/v1` pendant la transition ; extension VS Code en VSIX prive pour Linux, sans Marketplace, a installer a la main ; recette VS Code reelle hors CI ; runner Code Execution MCP verifie sous Linux seulement (Python 3.9 a 3.14), auto-revue sans revue independante, isolation `srt` documentee mais non integree ; machine de reference des budgets de performance non fixee ; Linux uniquement.

## [1.1.0] - 2026-11-19

Tag `v1.1.0` sur le commit de release de main. Jalon v1.1.0 de docs/RELEASES.md (E07, E08, E09), avec E06 en plus.

### Ajoute
- Controles NON VERIFIE detailles (raison, risque, criticite) et confirmation explicite verifiee par le serveur, perimee si la configuration ou les controles changent ; blocage des NON VERIFIE critiques en niveau hardened (E06, PR #31).
- Fusion automatique a trois voies de l'ecriture locale, proposee seulement avec une base fiable (contenu reellement ecrit par Forge, conserve hors du projet avec empreinte) et appliquee sur decision explicite ; conflits localises, resolution manuelle sinon, sauvegarde et rollback conserves (E07, PR #32).
- Socle de bout en bout des projets generes, sans dependance ajoutee ni scenario metier : temoin du paquet Python installe ou du livrable Node, job CI `Bout en bout (livrable)`, section E2E de TESTING.md avec les cas non applicables (E08, PR #35).
- Assistant de protection de branche GitHub : inspection en lecture seule du depot, de la branche, des checks CI et des permissions, puis commande `gh api` preparee et jamais executee. Seuls les controles reussis sont proposes, et le controle d'attribution est exige (E09, PR #36).
- Logo et favicon dans le README et l'interface web (PR #34).

### Modifie
- Un fichier existant remplace ou fusionne garde ses permissions, y compris apres un rollback ; un script genere reste executable (E07).
- Le niveau de securite hardened exige la verification en ligne : sans elle, l'archive et l'ecriture sont bloquees (E06).

Limites connues : protection de branche de main toujours a appliquer par le proprietaire (commande preparee par l'assistant E09) ; exception d'audit npm GHSA-fc5q-39xc-vjpf jusqu'au 2026-12-17 ; temoins E2E sans parcours metier ; seule la premiere page (100) de check-runs est lue par l'assistant E09 ; bases de fusion conservees localement, editions de l'apercu comprises ; recette Firefox executee en CI uniquement ; `tests/test_linux_scripts.py` instable sous forte charge ; Linux uniquement.

## [1.0.0] - 2026-11-19

Tag `v1.0.0` sur `9effa1d` (fusion de la PR #25) : jalon v1.0.0 de docs/RELEASES.md (E01 a E05), sans E06 ni les suivantes.

### Ajoute
- Scripts Linux `installer.sh` et `start.sh` : sans paquet, sans reseau ni privilege, reutilisant `start.py` (E04, PR #25).
- Garde d'attribution Git (`scripts/attribution_guard.py`) : hooks commit-msg et pre-push, job CI `attribution`, installation dans les depots existants et futurs, integration aux projets generes (E02, PR #26).
- Audit des refs Git et archive des branches `docs/*` (E01, PR #27).
- Audit des fichiers du depot (E03, PR #28).
- Politique de maintenance, plan des releases et controle CI du changelog et des statuts (E05, PR #29).

### Corrige
- CI de main rouge depuis l'avis GHSA-fc5q-39xc-vjpf sur les profils TypeScript generes (PR #30).

### Securite
- Exception datee et ciblee de l'audit npm des projets generes pour GHSA-fc5q-39xc-vjpf (picomatch <= 4.0.7, aucune version corrigee), expiration le 2026-12-17 ; tout autre avis reste bloquant (PR #30).
- Aucun agent IA ne peut apparaitre comme auteur, committer ou co-auteur sans etre refuse localement et en CI (E02).

Limites connues : protection de branche de main non configuree (le job CI d'attribution n'est pas obligatoire) ; exception d'audit npm jusqu'au 2026-12-17 ; Q14 partiel et Q15 (nettoyage automatise des worktrees) non construit ; anciens trailers d'attribution encore references par des refs GitHub `refs/pull/*` en lecture seule ; Linux uniquement.
