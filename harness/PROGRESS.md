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
- **[E9]** NON cochée : fichiers Docker/CI/sauvegarde + test_deploy livrés, 214/214, ruff propre. Vérifier bloqué (docker.sock refusé, voir BUGS). Si `docker ps` échoue encore : passer à E10.
- [E10-E12] en attente de clé, aucun appel réel. [E9] longtemps bloquée (docker.sock), 214/214.
- **[E13a]** E9 toujours bloquée (docker.sock refusé) ; E13 découpée en a-g. docs/securite.md (M1-M11) + test_securite (preuves vérifiées) — tests : 217/217 verts, ruff propre. Texte anti-données personnelles absent du front : E13b.
- **[E13b]** E9 toujours bloquée (docker.sock refusé). Rappel #privacy-hint sous la saisie tant que le projet n'a aucun message — e2e 14/14 (nouveau test rouge avant), 217/217, ruff propre.
- **[E13c]** E9 toujours bloquée (docker.sock refusé). evals/run_interview_evals.py (D1-D9, simulateur, juge, rapport) testé au faux client, jamais lancé sur l'API — tests : 235/235 verts, ruff propre. Interprétations D3-D5 : PROGRESS racine.
- **[E13d]** E9 toujours bloquée (docker.sock refusé). evals/run_dossier_evals.py (X1-X6, zip, budget) testé au faux client et faux Docker, jamais lancé en réel — tests : 242/242 verts, ruff propre.
- **[E13e]** E9 toujours bloquée (docker.sock refusé). test_exploitation : redémarrage/reprise, sauvegarde/restauration (faux docker), purge, vrai serveur démo ; rouges si le comportement est cassé — 245 tests verts, ruff propre.
- **[E13f]** E9 toujours bloquée (docker.sock refusé). README final + CHANGELOG 1.0.0 + test_readme (rouge avec l'ancien README) ; coûts « non mesurés » faute de clé — tests : 252/252 verts, ruff propre.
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
