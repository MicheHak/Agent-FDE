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
- **[E10]** En attente de clé : aucun appel réel, noté dans PROGRESS racine (tableau non coché). Case cochée selon SPEC critère 1. E9 toujours bloquée (docker.sock refusé) — tests : 214/214 verts, ruff propre.
- **[E11]** En attente de clé : aucune évaluation exécutée, part sans clé reportée à E13. Case cochée (consigne TODO). E9 toujours bloquée (docker.sock refusé) — tests : 214/214 verts, ruff propre.
- **[E12]** En attente de clé : aucune évaluation exécutée, part sans clé reportée à E13. Case cochée (consigne TODO). E9 toujours bloquée (docker.sock refusé) — tests : 214/214 verts, ruff propre.
- **[E9]** Retouches d'examen : inapplicables, docker.sock toujours refusé ; case laissée non cochée. test_deploy 7/7, compose config OK. Action humaine : voir BUGS (accès Docker, image alpine).
- **[E9]** Retouches d'examen (2e rapport) : docker.sock toujours refusé, non cochée. test_deploy 7/7, compose config OK (.env temporaire). Action humaine requise (BUGS) ; sans elle, passer à E13.
- **[E13a]** E9 toujours bloquée (docker.sock refusé) ; E13 découpée en a-g. docs/securite.md (M1-M11) + test_securite (preuves vérifiées) — tests : 217/217 verts, ruff propre. Texte anti-données personnelles absent du front : E13b.
- **[E13b]** E9 toujours bloquée (docker.sock refusé). Rappel #privacy-hint sous la saisie tant que le projet n'a aucun message — e2e 14/14 (nouveau test rouge avant), 217/217, ruff propre.
- **[E13c]** E9 toujours bloquée (docker.sock refusé). evals/run_interview_evals.py (D1-D9, simulateur, juge, rapport) testé au faux client, jamais lancé sur l'API — tests : 235/235 verts, ruff propre. Interprétations D3-D5 : PROGRESS racine.
- **[E13d]** E9 toujours bloquée (docker.sock refusé). evals/run_dossier_evals.py (X1-X6, zip, budget) testé au faux client et faux Docker, jamais lancé en réel — tests : 242/242 verts, ruff propre.
- **[E13e]** E9 toujours bloquée (docker.sock refusé). test_exploitation : redémarrage/reprise, sauvegarde/restauration (faux docker), purge, vrai serveur démo ; rouges si le comportement est cassé — 245 tests verts, ruff propre.
- **[E13f]** E9 toujours bloquée (docker.sock refusé). README final + CHANGELOG 1.0.0 + test_readme (rouge avec l'ancien README) ; coûts « non mesurés » faute de clé — tests : 252/252 verts, ruff propre.
- **[E13g1]** Checklist specs/13 dans PROGRESS racine + 2 tests (checklist, coût affiché) — 255/255, e2e 15/15, ruff propre. E9, E13g, E13 : docker.sock refusé, action humaine requise.
- **[E9]** Docker accessible : bloc « Vérifier » joué en entier (healthy, 401/[], en-têtes, UID, lecture seule, sauvegarde, SSE via Caddy) — 255 verts, ruff propre. Checklist specs/13 à actualiser en E13g.
- **[E13g]** Essais Compose réels (build, reprise, sauvegarde/restauration, purge, en-têtes, conteneur, secrets) ; checklist specs/13 actualisée, reste clé/recette/tag/US — 256/256, e2e 15/15, ruff propre.
