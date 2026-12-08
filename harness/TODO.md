# TODO — campagne « agent-fde »

> Une ligne-case = une tâche = un tour. L'ORDRE est contractuel : il encode les
> dépendances. L'agent coche, ajoute des sous-tâches, mais ne supprime jamais
> une ligne (la boucle s'arrête en code 4 si le compte baisse).
> **Une case se coche TELLE QUELLE** : jamais de bilan ajouté dans la case —
> le compte rendu va dans `PROGRESS.md` et le message de commit. Chaque tour
> futur relit ce fichier : le garder maigre.
>
> Une bonne tâche est **autoportante** (elle se comprend sans contexte),
> **vérifiable dans le tour même** par un test qui échoue sans elle, et **assez
> petite** pour tenir en une vingtaine d'appels d'outils. Ce qui ne rentre pas
> dans ce moule va dans `BUGS.md`, pas ici.
>
> ⚠ Une tâche ne laisse **jamais la suite rouge** derrière elle : la preuve (le
> test qui échoue) et le correctif qui la verdit tiennent dans la MÊME tâche.
> Un tour qui commite une suite rouge est traité comme une régression — le tour
> suivant doit la réparer avant de prendre une nouvelle case, et deux tours
> rouges d'affilée arrêtent la campagne.
>
> **`[P]`** sur une case = parallélisable : un groupe CONTIGU de cases `[P]`
> peut être mené de front par `./harness/parallel.sh N` (un `git worktree` par
> tâche, intégration séquentielle vérifiée). Ne marquer `[P]` que des tâches
> réellement INDÉPENDANTES — ni le même fichier, ni l'une qui suppose l'autre :
> deux tâches `[P]` qui se touchent partent en conflit et sont repayées. Une
> case sans `[P]` reste une barrière : tout ce qui la précède s'intègre avant.

- [x] **[E0]** Réaliser l'étape 0 « Socle du dépôt » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-00: Socle du dépôt »
- [x] **[E1]** Réaliser l'étape 1 « Configuration, logs, stockage » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-01: Configuration, logs, stockage »
- [x] **[E2]** Réaliser l'étape 2 « Chemins sûrs et outils de fichiers » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-02: Chemins sûrs et outils de fichiers »
- [x] **[E3]** Réaliser l'étape 3 « Blueprints et validateur » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-03: Blueprints et validateur »
- [x] **[E4]** Réaliser l'étape 4 « Client LLM et faux client » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-04: Client LLM et faux client »
- [x] **[E5]** Réaliser l'étape 5 « Moteur Découverte » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-05: Moteur Découverte »
- [x] **[E6]** Réaliser l'étape 6 « Moteur Construction » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-06: Moteur Construction »
- [ ] **[E7]** Réaliser l'étape 7 « API REST et SSE » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-07: API REST et SSE »
- [ ] **[E8]** Réaliser l'étape 8 « Front web » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-08: Front web »
- [ ] **[E9]** Réaliser l'étape 9 « Docker, CI, sauvegarde » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-09: Docker, CI, sauvegarde »
- [ ] **[E10]** Réaliser l'étape 10 « Essai réel (clé API) » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-10: Essai réel (clé API) » — NÉCESSITE ANTHROPIC_API_KEY : si absente, noter « en attente de clé » dans PROGRESS.md et cocher la case (voir BUGS.md)
- [ ] **[E11]** Réaliser l'étape 11 « Évaluations d'entretien » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-11: Évaluations d'entretien » — NÉCESSITE ANTHROPIC_API_KEY : si absente, noter « en attente de clé » dans PROGRESS.md et cocher la case (voir BUGS.md)
- [ ] **[E12]** Réaliser l'étape 12 « Évaluations de dossier » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-12: Évaluations de dossier » — NÉCESSITE ANTHROPIC_API_KEY : si absente, noter « en attente de clé » dans PROGRESS.md et cocher la case (voir BUGS.md)
- [ ] **[E13]** Réaliser l'étape 13 « Durcissement, documentation, livraison » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-13: Durcissement, documentation, livraison » — traite aussi tout ce qui ne demande pas de clé des étapes 10 à 12 laissées en attente
