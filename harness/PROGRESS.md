# Journal de bord — campagne « agent-fde »

> Une entrée par tour, écrite par l'agent au moment du commit : ce qu'il a
> fait, le résultat des tests, les décisions d'interprétation prises faute de
> pouvoir poser une question. C'est ce que lit le tour suivant, qui n'a aucune
> mémoire — et qui paie CHAQUE caractère de ce fichier en contexte.
> **Une entrée = 300 caractères au plus** ; le détail complet vit dans le
> message de commit. Au-delà de 15 entrées détaillées, résumer les plus
> anciennes en une ligne chacune (le volume compte, pas le nombre de lignes).

<!-- Format : - **[T1]** description — tests : n/n verts — note éventuelle -->
- **[E0]** Socle du dépôt : arborescence, deps épinglées, sync_specs, PROGRESS racine — tests : 2/2 verts, ruff propre — Makefile non exécuté (make absent) ; ruff exclut harness/ et specs/.
- **[E1]** config.py, logging_setup.py, storage.py + conftest — tests : 23/23 verts, ruff check et format propres. new_session() ne persiste pas (l'appelant sauve).
- **[E2]** tools.py : safe_rel_path(path, output_dir), write/read/list/delete, execute — tests : 66/66 verts, ruff propre. finalize à brancher en E3.
- **[E3]** blueprints.py (V1-V13), fake_llm.demo_dossier_files, finalize branché — tests : 125/125 verts, ruff check et format propres. Minimums répétés dans chaque bloc de render().
- **[E4]** llm.py, prompts.py, FakeClient — tests : 144/144 verts, ruff check et format propres. on_text synchrone ; DemoClient pas encore écrit.
