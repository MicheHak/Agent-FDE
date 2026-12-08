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
- **[E2]** tools.py : safe_rel_path(path, output_dir), write/read/list/delete, execute — tests : 66/66 verts, ruff propre. finalize à brancher en E3.
- **[E3]** blueprints.py (V1-V13), fake_llm.demo_dossier_files, finalize branché — tests : 125/125 verts, ruff check et format propres. Minimums répétés dans chaque bloc de render().
- **[E4]** llm.py, prompts.py, FakeClient — tests : 144/144 verts, ruff check et format propres. on_text synchrone ; DemoClient pas encore écrit.
- **[E5]** discovery.py, build.py (start/cancel vides pour E6) — tests : 173/173 verts, ruff check et format propres. Verrou par session laissé à E7 ; champ de log project_level.
- **[E6]** build.py complet ; cancel et reopen asynchrones — tests : 187/187 verts, ruff check et format propres. E7 : en file d'attente, phase encore done/error (voir PROGRESS racine).
- **[E7]** main.py (REST, SSE, zip, lifespan), tests API/SSE, couverture min 80 — tests : 206/206 verts, couverture 99 %, ruff propre ; health/config vérifiés au curl. Démo sans DemoClient jusqu'à E8.
- **[E8]** Front web (index, styles, app.js, vendor), DemoClient, e2e E1-E10 + captures — tests : 207/207 verts, e2e 13/13 (Chrome système), ruff propre. test_api attend désormais DemoClient.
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
