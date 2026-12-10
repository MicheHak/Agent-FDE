# Journal de bord — campagne « agent-fde »

> Une entrée par tour, écrite par l'agent au moment du commit : ce qu'il a
> fait, le résultat des tests, les décisions d'interprétation prises faute de
> pouvoir poser une question. C'est ce que lit le tour suivant, qui n'a aucune
> mémoire — et qui paie CHAQUE caractère de ce fichier en contexte.
> **Une entrée = 300 caractères au plus** ; le détail complet vit dans le
> message de commit. Au-delà de 15 entrées détaillées, résumer les plus
> anciennes en une ligne chacune (le volume compte, pas le nombre de lignes).

<!-- Format : - **[T1]** description — tests : n/n verts — note éventuelle -->
- [E0] socle du dépôt, 2/2.
- [E1] config, logs, stockage, 23/23.
- [E2] tools.py, 66/66.
- [E3] validateur V1-V13, 125/125.
- [E4] llm, prompts, FakeClient, 144/144.
- [E5] discovery.py, 173/173.
- [E6] build.py complet, 187/187.
- [E7] API REST/SSE, couverture 99 %, 206/206.
- [E8] front et DemoClient, 207/207, e2e 13/13.
- [E9-E13f] E9 bloquée (docker.sock) ; E13a-f : sécurité, rappel de confidentialité, scripts d'évals, exploitation, README ; 252/252.
- **[E13g1]** Checklist specs/13 dans PROGRESS racine + 2 tests (checklist, coût affiché) — 255/255, e2e 15/15, ruff propre. E9, E13g, E13 : docker.sock refusé, action humaine requise.
- **[E9]** Docker accessible : bloc « Vérifier » joué en entier (healthy, 401/[], en-têtes, UID, lecture seule, sauvegarde, SSE via Caddy) — 255 verts, ruff propre. Checklist specs/13 à actualiser en E13g.
- **[E13g]** Essais Compose réels (build, reprise, sauvegarde/restauration, purge, en-têtes, conteneur, secrets) ; checklist specs/13 actualisée, reste clé/recette/tag/US — 256/256, e2e 15/15, ruff propre.
- **[E13]** 4 tests e2e (US-03 CA5, US-08 CA2, US-12 CA2), rouges front cassé ; revue des US. Vérifier : ruff, 256/256, e2e 19/19, Compose healthy. grep : motif V5 seul. Tag laissé à l'humain. COMPLETE.
- **[E13]** Retouches d’examen : motif V5 coupé, grep des clés vide (dépôt et conteneur), PROGRESS corrigé, 1 test rouge avant. 257/257, e2e 19/19, ruff propre. COMPLETE.
- **[E10]** NON cochée : smoke_real + test, 3 essais réels (51 423 tok), seul « ≤2 questions » échoue. Prochain : E11 (prompt) puis rejouer E10. Evals : écrire .tokens d'abord (BUGS).
- **[E10]** Retouches d'examen : smoke_real code 0 (6/6, 19 071 tok), prompt et tokens E11 (2/3 complètes) consignés dans PROGRESS racine. Suite : E11.
- **[E11]** Évals d'entretien RÉUSSI (3e complète, D4 83 %), rapport dans docs/evals ; libellé du rapport partiel corrigé (test). 1,79 M tok ce tour, 3,73 M cumulés. Tests verts, ruff propre.
- **[E12]** Évals de dossier : poc, equipe passent X1/X3/X5 ; production coupé (réseau). BLOCAGE plafond (9,21 M/10 M) : AUCUN autre appel réel. Juge KO = résultat gardé (test). Tests verts, ruff propre.
- **[E12]** Retouches d'examen : README « Coûts constatés » rempli (poc, equipe ; production non mesuré), test comparé au rapport archivé, PROGRESS racine aligné. Tests verts, ruff propre.
- **[E13h]** Mesure d'entretien au README, checklist à jour (cache coché ; écart US-06 CA2, US-09 CA2), 2 tests rouges avant. Suite verte, couverture 99 %, e2e 20/20, Compose healthy, ruff propre. COMPLETE (restes humains dans PROGRESS racine).
- **[E12b]** `production` réel : RÉUSSI (X1, X3, X5, juge 4-5), 2,91 M tok, 2052 s ; cumul 12,12 M. Reste : proportionnalité 3 sur poc/equipe, non remesurée. README, checklist, 1 test rouge avant. Suite verte, ruff propre.
- **[F1]** Backend questions structurées : outil `ask_user` (tools-ask.json), validation serveur, événement SSE `ask`, `pending_ask` en session + `ask` dans la vue ; tests/test_ask.py (11 tests). Suite verte, ruff propre.
- **[F1]** Retouches d'examen : faux client de démonstration émet ask_user (single+scale) au 1er tour ; test_demo vérifie événement ask et vue session. Suite verte, ruff propre.
- **[F2]** Front des questions structurées (single/multi/scale/yesno, « Autre… », réponse lisible, mobile) ; 5 tests e2e, captures. Suite verte, ruff propre.
- F2 retouches d'examen : breaks:true pour messages utilisateur (une ligne par question), test scale vérifie valeur et ligne envoyée ; e2e -k ask 5/5.
- Retouches F2 : régression test_securite corrigée (littéral DOMPurify.sanitize(marked.parse(text)) rétabli, \n→saut forcé pour messages user) ; suite 100 %, e2e ask 5/5.
- **[F3]** Prompt `ask_user`, simulateur et smoke adaptés (+5 tests) ; smoke réel 6/6 ; évals ÉCHEC (D9 78 %, D1 P2), 1 reprise ciblée faite, 1,41 M tok, documenté dans PROGRESS racine. Suite verte.
- **[F4]** Documentation 1.1.0 : README (questions à choix + capture), CHANGELOG, tableau des évolutions racine. Tests 98,6 % couverture, e2e verts, compose app healthy.
- F4 retouches d'examen : __version__ passée à 1.1.0 (health, OpenAPI, generator_version) ; tests mis à jour, suite verte.
- **[F5]** Ligne d'avancement serveur (+2 tests), bornes du slider (e2e, capture) ; évals réelles : D9 100 %, plafond 1 M atteint à 4/6 personas, `experience` 3,4 : ÉCHEC documenté. Suite verte, ruff propre.
- **[F6]** Évals de confirmation : ÉCHEC (D5 83 %, D8 84 %, experience 3,6 ; P5 sans retour du juge), 1,06 M tok, 13 min. Rapport copié dans docs/evals, Blocages à jour.
- **[F7]** Indicateur de progression : `progress` dans la vue (tour, fichiers, activité), bandeau animé, alerte 5 min/flux perdu, état final ; +2 unitaires, +1 API, +3 e2e, captures. Suite verte, e2e verts, ruff propre.
- F7 retouches d'examen : flux SSE build/events (+front, reconnexion), progression remise à zéro au passage en building ; +2 API, +1 e2e. Suite verte.
- F8 (evolution 08) : règles V14–V16 du validateur + section de durcissement dans build-system.md ; suite verte, aucun appel réel.
- F8 retouches d'examen : V16 ne vise plus que les listes d'outils autorisés (interdits et .md ignorés) ; test élargi ; suite verte.
- F8b : V16 rattache les listes d'interdits multi-lignes (crochets, parenthèses, antislash, YAML) ; npm/pnpm/yarn ajoutés comme npx. Tests 296/296 verts, ruff ok.
- F8b retouches d'examen : V16 ne compte la profondeur qu'après la clé (appel multi-lignes vu) et ne signale que sous une clé d'autorisés (assert/commentaire ignorés). Tests 100 %.
- F8b retouches 2 : --allowedTools/--allowed-tools reconnus comme clé d'autorisés, _DENY_MARK supprimé ; test_validator 57/57.
- F9 : nombre de fichiers attendus par niveau (blueprints.json : 25/50/70, plancher = obligatoires), libellé « estimation dépassée » ; +1 unitaire, e2e progress 4/4, suite verte, ruff ok.
- F9 retouches d'examen : e2e avec attendu réaliste (50), captures progression régénérées ; e2e progression 4/4.
- Vérification finale : toutes cases cochées, suite 100 %, ruff ok, couverture 98 %, specs/ intact ; status COMPLETE.
- F11 : V18–V22 (untrusted_rules.py), revue adverse (review.py, ADVERSARIAL_REVIEW), section prompt, +tests ; suite verte, ruff ok.
- F11 retouches d'examen (4/4) : revue inexploitable relancée puis signalée, revue sautée faute de budget signalée, détection SDK/.sh sans faux positif scripts/, V22 ignore les séparateurs obligatoires ; suite verte, ruff ok.
- F11 retouches d'examen (2/2) : V22 accepte les séparateurs \n/\t/\r ; revue bloquante qui dépasse le budget : dossier livré et signalé ; suite verte, ruff ok.
