# TODO — campagne « @@CAMPAIGN@@ »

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

- [ ] **[T1]** <!-- verbe à l'infinitif, fichier(s) visé(s), preuve attendue -->
- [ ] **[T2]**
