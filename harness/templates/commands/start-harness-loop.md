---
description: Lance la boucle autonome du harness (état des lieux, préflight, lancement en arrière-plan, bilan)
argument-hint: [COLLAB_MODE=solo|cross-review|dual-review] [MAX_TURNS=n] [MAX_TOKENS=n] [MAX_WALL_MINUTES=n] [MAX_COST=n] [--check]
---

Tu pilotes le lancement de la campagne du harness (`@@HARNESS@@/loop.sh`) depuis Claude : Claude est donc toujours l'IA principale et Codex le reviewer en mode croisé. Arguments reçus : `$ARGUMENTS` — réglages reconnus : `COLLAB_MODE=solo|cross-review|dual-review`, `MAX_TURNS=n`, `MODEL=<nom>`, `AUDIT_MODEL=<nom>`, `MAX_COST=<dollars>` (si le CLI publie un coût), `MAX_TOKENS=n`, `MAX_WALL_MINUTES=n`, et `--check`.

Sous Claude/API, proposer `MAX_COST`. Sous Codex avec abonnement, ne jamais inventer de dollars : proposer ensemble `MAX_TURNS`, `MAX_TOKENS` et `MAX_WALL_MINUTES`; le monitor affiche le coût seulement quand le CLI en publie un.

## 1. État des lieux — avant tout lancement

- Si `@@HARNESS@@/.lock` existe : lis `@@HARNESS@@/.lock/info` (PID du chef, branche, heure de départ). `kill -0 <pid>` dit si la boucle est vivante : vivante → STOP, une boucle tourne déjà, ne lance rien ; morte → verrou orphelin, que `./@@HARNESS@@/loop.sh --stop` lève proprement (jamais de `rm -r` à la main tant que ce n'est pas établi).
- Ce répertoire est-il partagé avec une autre session Claude (ou un humain) qui y commite ou change de branche ? Deux sessions dans un même répertoire partagent un seul `HEAD` : la boucle s'arrêterait en code 12 à la première bascule, et les `git add -A` des tours emporteraient le travail du voisin. La règle : **un `git worktree` par campagne** (`git worktree add ../<campagne> -b campagne-<nom>`), et la boucle se lance depuis ce worktree.
- Lis `@@HARNESS@@/status.txt`, compte les cases de `@@HARNESS@@/TODO.md` (cochées vs non cochées) et les dernières lignes de `@@HARNESS@@/PROGRESS.md`. Résume où en est la campagne : jamais démarrée / en cours (n tâches restantes) / revendiquée COMPLETE.
- Si tout est coché et le statut COMPLETE : rien à lancer — passe directement au bilan (§4).
- `git status --porcelain` : la boucle commite en `git add -A`. S'il y a des fichiers modifiés, distingue deux cas — **du travail d'agent orphelin** (session précédente coupée) : `./@@HARNESS@@/loop.sh --rescue` le vérifie et le commite sans consommer de quota, à jouer avant de relancer ; **les modifications en cours de l'utilisateur** : les commiter ou les remiser, sinon elles partiraient dans le commit d'une tâche.
- `git branch --show-current` : annonce TOUJOURS la branche courante — la boucle commite dessus, et s'arrête (code 12) si elle change sous ses pieds. Si c'est la branche principale, propose une branche dédiée (`git checkout -b campagne-<nom>`, ou mieux un worktree) : l'abandon devient gratuit. Si une campagne a déjà des tours joués sur une autre branche, il faut être SUR cette branche pour reprendre (les fichiers de pilotage voyagent avec elle).
- Si `@@HARNESS@@/status.txt` dit déjà COMPLETE et que tout est coché, la boucle le vérifie elle-même au démarrage (suite rejouée) et sort en 0 sans lancer d'agent : un lancement par erreur ne coûte rien.

## 2. Avertir et confirmer

Avant de lancer (sauf en mode `--check`), rappelle ces points et demande une confirmation explicite (AskUserQuestion) :

1. Ce que `STOP_APP` de `@@HARNESS@@/project.sh` exécute à chaque tour, si ce n'est pas `true` (souvent : arrêter l'application pour pouvoir compiler) — et les conséquences pour l'utilisateur pendant la campagne.
2. La boucle lance Claude comme rédacteur. En `cross-review` (recommandé), Codex examine chaque livraison en lecture seule ; en `dual-review`, Claude rend aussi un second avis. Chaque appel consomme le quota du fournisseur concerné.
3. Durée : jusqu'à 30 min par tour, 40 tours par défaut — proposer `MAX_TURNS=3` pour une première session courte si l'utilisateur hésite (la boucle reprend ensuite exactement où elle s'était arrêtée).

## 3. Préflight puis lancement

- Préflight (outil Bash — c'est un script shell) : `./@@HARNESS@@/loop.sh --check`. S'il échoue, diagnostique avant tout : outil manquant ? build cassé ? application encore lancée ? Ne lance jamais la campagne sur un préflight rouge. Avant la première session, `--check` scelle lui-même le compte de tests de départ dans `SPEC.md` (à la place de « à mesurer (…) ») et le commite si le fichier était propre ; s'il dit « COMMIT it », commite `SPEC.md` avant de lancer.
- Si `$ARGUMENTS` contient `--check` : rends le verdict et arrête-toi là.
- Lancement, en arrière-plan (`run_in_background`), en fixant explicitement l'IA depuis laquelle l'utilisateur lance :
  `AGENT_BIN=claude AGENT_PROVIDER=claude COLLAB_MODE=cross-review CODEX_BIN=codex MAX_TURNS=… MAX_TOKENS=… MAX_WALL_MINUTES=… MODEL=… ./@@HARNESS@@/loop.sh`
  Remplace `cross-review` seulement si `$ARGUMENTS` demande `solo` ou `dual-review`.
- **Puis lance le tableau de bord**, toujours en arrière-plan, et donne l'URL :
  `python @@HARNESS@@/monitor-server.py` — le serveur réserve atomiquement un port libre, imprime l'URL et l'enregistre dans `@@HARNESS@@/logs/monitor.state`. Les accès de polling restent silencieux. Utilise l'URL réellement imprimée, jamais un port supposé. C'est la visibilité continue de la campagne.
- Dis que la boucle tourne en tâche de fond et qu'il sera prévenu à la fin. Entre-temps, s'il demande où ça en est : lis `@@HARNESS@@/logs/loop.log` (ce que la BOUCLE a décidé : sauvetages, verdict de la suite après chaque tour, rejeux d'API, motif d'arrêt), `@@HARNESS@@/PROGRESS.md` et `git log --oneline` — ne relance jamais une deuxième boucle.
- Pour relever un plafond sans arrêter : écrire la nouvelle valeur dans `@@HARNESS@@/logs/MAX_COST`, `MAX_TOKENS`, `MAX_WALL_MINUTES` ou `MAX_TURNS`. La boucle la lit en tête du tour suivant puis consomme le fichier.

## 4. À la fin (notification du processus en arrière-plan)

Interprète le code de sortie de `loop.sh` :

| Code | Sens | Réaction |
|---|---|---|
| 0 | COMPLETE vérifié (tests relancés par la boucle) | bilan, féliciter |
| 2 | fichier protégé réécrit (l'objectif gelé) — au démarrage aussi, s'il a été réécrit et commité entre deux sessions | le `❌` donne la commande exacte (`git checkout <sha> -- <fichier>`, puis commit si le tour l'avait commité) ; changement voulu entre deux sessions : `rm @@HARNESS@@/logs/gel.sha` re-scelle |
| 3 | des tests ont disparu (pendant un tour, ou depuis la dernière session vérifiée) | inspecter le dernier commit — triche probable de l'agent. Baisse **voulue** (tâche qui retire des tests) : la déclarer sur la ligne de la tâche (`[tests:-N]`), accepter le compte (`echo N > @@HARNESS@@/logs/tests.count`), puis relancer — l'examen sauté est rejoué au démarrage |
| 4 | des tâches effacées de TODO.md | idem, restaurer |
| 5 | 3 tours sans commit | lire le dernier log : tâche bloquée ou ambiguë |
| 6 | limite de tours atteinte | normal si campagne longue — proposer de relancer |
| 7 | l'agent plante en boucle, ou API indisponible après plusieurs tentatives, ou deux tours de suite coupés par `TURN_TIMEOUT`, ou un CLI qui meurt en cours de tour (code 124 bien avant la borne) — le `❌` final dit lequel | quota / réseau / auth — voir `turn-*.debug.log` ; timeout — découper la tâche, ou `TURN_TIMEOUT=…` ; CLI mort — `turn-*.err` et `turn-*.log`, relever `TURN_TIMEOUT` n'y change rien |
| 8 | BOM UTF-8 perdu sur un fichier fragile | restaurer le BOM avant tout commit |
| 9 | **deux** tours de suite laissent un chantier rouge non commité | `git status` / `git diff`, corriger à la main ou `git checkout -- .`, puis relancer |
| 10 | plafond de coût atteint (`MAX_COST`) | arrêt propre en fin de tour, rien de perdu — relancer, ou relever le plafond (la prochaine fois, à chaud : `echo N > @@HARNESS@@/logs/MAX_COST`) |
| 11 | **deux** tours de suite laissent la suite de tests rouge | une régression a été commitée et le tour suivant n'a pas su la réparer : jouer les tests à la main, corriger, puis relancer |
| 12 | la branche a changé sous la boucle | une autre session travaille dans ce répertoire (ou l'agent a basculé) : rien n'a été commité ailleurs par la boucle ; revenir sur la branche de la campagne, et donner à chaque campagne son `git worktree` |
| 13 | plafond de jetons atteint, ou un appel ABOUTI n'a publié aucune mesure (plafond inerte) | relancer avec un plafond ajusté ; un appel coupé ou en échec sans mesure ne vaut pas 13 : il est compté « unmeasured » et affiché (« incomplete total ») |
| 14 | durée maximale de session atteinte | arrêt propre en fin de tour ; relancer pour continuer |
| 15 | Git non inscriptible, commit parent refusé, ou panne d'infrastructure répétée (`index.lock` refusé) | vérifier les ACL/worktree et les hooks ; le travail est conservé dans l'arbre |
| 16 | contexte obligatoire hors budget (`CONTEXT_POLICY=fail`) | résumer les journaux, `--archive-done`, ou relever `CONTEXT_BUDGET` |
| 17 | l'examinateur a modifié Git ou créé des fichiers | inspecter `git status` et `@@HARNESS@@/logs/review-integrity.block`, résoudre, retirer le marqueur |
| 18 | arrêt d'un processus NON CONFIRMÉ (délai ou `taskkill` refusé) | lire `@@HARNESS@@/logs/stop-unconfirmed`, éteindre les PID, puis `./@@HARNESS@@/loop.sh --confirm-stopped` ; ni `--rescue` ni relance avant |
| 22 | examens manquants : `REVIEW_UNAVAILABLE_MAX` examens indisponibles d'affilée (l'examinateur est en panne), ou COMPLETE vérifié avec des tours jamais examinés (`@@HARNESS@@/logs/review-missing`) — le `❌` dit lequel | panne : lire le dernier `audit-*.log`, réparer l'examinateur, relancer. Tours non examinés : les relire avec l'utilisateur (tâche, tour, commit dans le fichier), puis supprimer `@@HARNESS@@/logs/review-missing` et relancer |
| 23 | COMPLETE vérifié, mais la suite d'acceptation cachée (`ACCEPTANCE_CMD`) est rouge — travail commité | NE PAS relancer l'agent ni lui montrer la sortie : `@@HARNESS@@/logs/acceptance-*.log` est pour l'utilisateur, qui décide (nouvelles tâches, `IN_PROGRESS`) |
| 130 | arrêt : `--stop` (l'agent a fini, rien n'a été vérifié), ou `--stop-now`, Ctrl-C, TERM (agent interrompu) | normal ; `--rescue` sauve le travail du tour s'il y en a |

Puis rends le bilan : commits produits (`git log --oneline` depuis le sha de départ), tâches cochées avant/après, dernières lignes de `PROGRESS.md`, contenu nouveau de `BUGS.md`. Rappelle `FINISH_HINT` de `project.sh` s'il est renseigné, et la relecture des commits tâche par tâche.

Signale toujours ces deux cas, qui ne sont pas des erreurs mais demandent une relecture humaine :

- un **commit « rescue »** dans le journal : la boucle a commité elle-même le travail d'un tour coupé (tests verts, mais personne n'a relu la tâche). Les cases que ce tour avait cochées ont été **décochées** par la boucle : le tour suivant les vérifie sur pièces et les coche lui-même ; la dette est inscrite dans `BUGS.md` ;
- `@@HARNESS@@/logs/turns.tsv` : une ligne par tentative (durée, `rc`, motif d'arrêt, appels d'outils consommés). Un `subtype=error_max_turns` ⇒ relancer avec `AGENT_MAX_TURNS` plus haut ; des `essai2`/`essai3` ⇒ l'API était en surcharge, aucun tour perdu ; une ligne `SANS-TEST` ⇒ ce commit livre du **code produit** (`CODE_PATHS_RE` de `project.sh`) sans test neuf, à relire en priorité.
