---
description: Lance le chantier PARALLÈLE du harness — N tâches [P] de front, un git worktree par tâche, intégration séquentielle vérifiée (parallel.sh)
argument-hint: "N (nombre d'ouvriers) [COLLAB_MODE=solo|cross-review|dual-review] [--check | --status | --stop | --clean]"
---

Tu pilotes le chantier parallèle du harness (`@@HARNESS@@/parallel.sh`). Arguments reçus : `$ARGUMENTS`. Le principe : chaque tâche marquée `[P]` dans `@@HARNESS@@/TODO.md` part dans son propre `git worktree` avec un `loop.sh` normal ; le chef intègre les branches UNE PAR UNE, suite complète rejouée à chaque merge ; un conflit ou un rouge renvoie la tâche en file (elle est REFAITE sur la base à jour, jamais résolue à la main par un merge semi-automatique).

## 1. État des lieux — avant tout lancement

- `@@HARNESS@@/.lock` présent : lis `.lock/info`. `mode=parallel` → un chef tourne peut-être (`kill -0 <pid>`) ; sinon c'est une boucle classique. Vivant → STOP, ne lance rien. Mort → verrou orphelin : `rm -r @@HARNESS@@/.lock` après l'avoir dit.
- `./@@HARNESS@@/parallel.sh --status` : les chantiers en cours, l'état des tâches, ce qui est éligible.
- Regarde `@@HARNESS@@/TODO.md` : y a-t-il un groupe CONTIGU de cases `[P]` non cochées ? Sans `[P]`, le chantier avance quand même mais séquentiellement (lot de 1) — dis-le, et propose de marquer `[P]` les tâches indépendantes si l'utilisateur le souhaite (c'est LUI qui juge l'indépendance, pas toi).
- Demande N à l'utilisateur s'il ne l'a pas donné. Rappelle le coût : **le quota est multiplié par N**, et N suites de tests tourneront en même temps sur sa machine.

## 2. Préflight

- `./@@HARNESS@@/parallel.sh N --check` : branche, arbre propre, cases identifiées, worktrees possibles.
- `./@@HARNESS@@/loop.sh --check` s'il n'a jamais tourné ici : c'est lui qui scelle le compte de tests de départ.
- La suite du projet doit supporter des exécutions SIMULTANÉES (une par worktree). Port fixe, base partagée, `STOP_APP` qui tue au nom du processus : autant de raisons de rester en séquentiel — dis-le franchement si tu le détectes dans `project.sh`.

## 3. Lancer, en arrière-plan

```bash
AGENT_BIN=claude AGENT_PROVIDER=claude COLLAB_MODE=cross-review CODEX_BIN=codex ./@@HARNESS@@/parallel.sh N > @@HARNESS@@/logs/parallel-console.log 2>&1 &
```

Remplace `cross-review` seulement si `$ARGUMENTS` demande `solo` ou `dual-review` : c'est le réglage de `/start-harness-loop`, pour qu'une campagne garde le même examinateur quelle que soit la commande qui la lance. Les ouvriers héritent de ces variables.

Puis surveille : `./@@HARNESS@@/parallel.sh --status`, et `@@HARNESS@@/logs/parallel/parallel.log` (décisions du chef : départs, intégrations, rejeux). La sortie de chaque ouvrier est dans `@@HARNESS@@/logs/parallel/worker-<slug>.out`.

## 4. Arrêter, reprendre, nettoyer

- Arrêt propre : `./@@HARNESS@@/parallel.sh --stop` — les ouvriers finissent leur tour, rien de plus n'est intégré, code 130. L'état est sur disque : relancer `./@@HARNESS@@/parallel.sh N` REPREND (les ouvriers arrêtés repartent dans leur worktree, les finis s'intègrent).
- Code **20** : une tâche a échoué même après rejeu. Son worktree est CONSERVÉ — inspecte `@@HARNESS@@/logs/parallel/parallel.log` et la sortie de l'ouvrier, règle la cause avec l'utilisateur, puis `--clean` et relance.
- Code **22** : un examen n'a pas eu lieu. Examinateur en panne chez un ouvrier : le réparer, puis relancer (le worktree repart tel quel). Campagne COMPLETE avec des tours jamais examinés : les relire avec l'utilisateur (`@@HARNESS@@/logs/review-missing`), supprimer le fichier, relancer — surtout pas `--clean`.
- `--clean` : supprime worktrees, branches `par/*` et état — seulement quand plus rien ne tourne.

## Bilan à donner

Cases cochées avant → après, commits d'intégration (`git log --oneline`), rejeux éventuels et leur cause, coût si publié, et ce qui reste dans le TODO.
