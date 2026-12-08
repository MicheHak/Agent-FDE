---
description: Clôture guidée d'une campagne du harness — vérification du fini, relecture des commits, restes humains, rangement
---

Tu déroules la clôture d'une campagne du harness, en vérifiant au lieu de croire sur parole.

## 1. Vérifier la réalité du « fini »

- Toutes les cases de `@@HARNESS@@/TODO.md` cochées ? `@@HARNESS@@/status.txt` à COMPLETE ? Sinon : dis précisément ce qui manque et renvoie vers `/harness-status` ou `/start-harness-loop` — ne clôture pas une campagne inachevée sans accord explicite.
- Propose de re-jouer les tests toi-même, avec confirmation : la commande exacte est `TEST_CMD` dans `@@HARNESS@@/project.sh` (prévenir de ce que fait `STOP_APP` si ce n'est pas `true`). Compare le nombre de tests au point de départ noté dans `@@HARNESS@@/SPEC.md` : il doit avoir AUGMENTÉ.
- Reprends un à un les critères d'acceptation de `@@HARNESS@@/SPEC.md` et dis, pour chacun, s'il est vérifié — et par quoi.

## 2. Relecture des commits

- `git log --oneline --reverse` depuis le début de la campagne ; regroupe par identifiant de tâche. Pour chaque groupe : les commits, les tests ajoutés, la documentation amendée.
- **Priorité de relecture** : les lignes `SANS-TEST` de `@@HARNESS@@/logs/turns.tsv` (code produit livré sans test neuf) et les commits « rescue » (commités par la boucle, tests verts mais tâche jamais relue — la dette est inscrite dans `BUGS.md`).
- Signale tout commit de la période sans identifiant de tâche : il doit s'expliquer.

## 3. Le reste-à-faire humain

Extrais de `@@HARNESS@@/BUGS.md` la liste « Reste-à-faire humain » ET les défauts découverts en route ; rends-en une liste d'actions claire et ordonnée. C'est le livrable principal de la clôture : rien ne doit s'y perdre.

## 4. Rangement (chaque étape avec accord explicite)

- Ce que `FINISH_HINT` de `project.sh` rappelle (relancer une application arrêtée, par exemple), plus la recette manuelle si le projet en a une.
- Proposer : garder `@@HARNESS@@/` pour une campagne future (`/new-harness-campaign`) ou le supprimer. La suppression est une décision de l'utilisateur — jamais d'office ; rappeler que l'historique git conserve tout.
- Proposer un commit de clôture si des fichiers de `@@HARNESS@@/` restent modifiés non commités.

## 5. Bilan final

Chiffres : tours joués, commits produits, tests avant/après, coût cumulé (`logs/loop.log`) — puis la liste des actions humaines restantes (§3).
