---
description: Remet le harness à neuf — efface la campagne (objectif, tâches, journaux, verrou) et régénère des fichiers vierges, sans toucher au moteur
argument-hint: "campagne (défaut) pour ne remettre à zéro que la campagne, ou complet pour régénérer aussi project.sh"
---

Tu remets le harness à neuf. Portée demandée : `$ARGUMENTS` (vide = `campagne`).

C'est la commande la plus destructrice du lot : elle efface du travail. Rien ne
part avant que l'état courant soit **dans git**, et rien ne part sans un accord
explicite de l'utilisateur. Le MOTEUR n'est jamais touché — pour le mettre à
jour, c'est `/harness-update`.

## 0. Garde-fous — dans cet ordre, sans en sauter un

- `@@HARNESS@@/.lock` présent : une boucle tourne (ou un verrou est orphelin).
  **STOP.** N'efface rien. Renvoie vers `/stop-harness-loop`, qui joue
  `./@@HARNESS@@/loop.sh --stop` — lui seul sait distinguer une boucle vivante
  d'un verrou mort.
- `git rev-parse --git-dir` : hors dépôt git, il n'y a pas d'archive possible.
  **STOP** — dis-le, et n'efface rien.
- `git status --porcelain` : arbre sale = un tour a été coupé avant son commit.
  Propose `./@@HARNESS@@/loop.sh --rescue` (il commite si et seulement si les
  tests sont verts, sans consommer de quota) avant d'aller plus loin.

## 1. Dire ce qui va disparaître, avant de le faire

Compte et montre, sans rien modifier :

- `@@HARNESS@@/TODO.md` : cases cochées / total, et le titre de campagne.
- `@@HARNESS@@/BUGS.md` : le reste-à-faire humain et les défauts découverts en
  route qui ne sont pas encore traités. **C'est ce qui se perd le plus cher** —
  propose de le recopier ailleurs, ou de le vider dans un ticket, avant l'effacement.
- `@@HARNESS@@/PROGRESS.md`, `@@HARNESS@@/DECISIONS.md` : le récit et les
  arbitrages de la campagne.
- `@@HARNESS@@/logs/` : taille et contenu.

⚠ **Les journaux ne sont PAS dans git** : `@@HARNESS@@/logs/.gitignore` contient
`*`. Le commit de l'étape 2 n'en sauvera rien. `logs/turns.tsv` (une ligne par
tour, coût compris) et `logs/audit.tsv` (l'examen, tâche par tâche) sont la
seule mesure quantifiée de la campagne. Si elle compte, **déplace le dossier au
lieu de l'effacer** :

    mv @@HARNESS@@/logs ../logs-harness-$(date +%Y%m%d-%H%M)

## 2. Archiver — le seul filet

    git add @@HARNESS@@ && git commit -m "harness : archive avant remise à neuf"

Pas de copie de fichiers à côté : l'archive, c'est l'historique. Sans ce commit,
l'étape 4 est irréversible. Si rien n'est à commiter, dis-le et continue.

## 3. Choisir la portée (AskUserQuestion si `$ARGUMENTS` ne tranche pas)

- **`campagne`** — objectif, tâches, journal, décisions, défauts, verrou, sceau
  de gel. **`project.sh` est conservé** : la commande de test, le motif de
  comptage, la liste noire, les réglages de l'examen. C'est le choix par défaut,
  et presque toujours le bon : ces réglages ont coûté du temps à ajuster et ne
  dépendent pas de la campagne.
- **`complet`** — tout ce qui précède, plus `project.sh`, qui sera régénéré par
  détection de pile. À ne choisir que si le projet lui-même a changé de nature.
  Prévenir : tout réglage manuel de `project.sh` sera perdu, et le préflight
  refusera de démarrer tant que la commande de test n'aura pas été revérifiée.

## 4. Exécuter

Effacer, puis laisser `init.sh` reposer des gabarits vierges — ne réécris aucun
de ces fichiers à la main, les gabarits de `@@HARNESS@@/templates/` sont la
référence.

Portée `campagne` :

    rm -rf @@HARNESS@@/.lock @@HARNESS@@/logs
    rm -f  @@HARNESS@@/SPEC.md @@HARNESS@@/TODO.md @@HARNESS@@/TODO-archive.md \
           @@HARNESS@@/PROGRESS.md @@HARNESS@@/DECISIONS.md @@HARNESS@@/BUGS.md \
           @@HARNESS@@/CLAUDE.md @@HARNESS@@/prompt.md @@HARNESS@@/status.txt \
           @@HARNESS@@/LESSONS.md
    ./@@HARNESS@@/init.sh

Portée `complet` : la même chose, plus `rm -f @@HARNESS@@/project.sh` avant
l'appel, et `./@@HARNESS@@/init.sh --name "<nom de la campagne>"`.

Trois points qui se paient si on les ignore :

- **N'appelle JAMAIS `init.sh --force` ici.** Il réécrit `project.sh` *et* les
  fichiers de campagne d'un seul geste, sans distinguer les deux portées.
  Effacer d'abord, puis appeler `init.sh` nu, donne exactement le résultat voulu :
  il ne recrée que ce qui manque et laisse intact ce qui reste.
- Le sceau de l'objectif (`@@HARNESS@@/logs/gel.sha`) part avec `logs/`. C'est
  ce qui permet à la prochaine campagne de démarrer ; s'il survivait à un
  nouveau `SPEC.md`, la première session refuserait en code 2.
- `init.sh` n'écrase aucune commande déjà présente dans `.claude/commands/`.
  Pour repartir des versions courantes, liste d'abord celles qui viennent du
  harness, supprime celles que tu veux rafraîchir, puis relance `init.sh`.

## 5. Vérifier

- `./@@HARNESS@@/lint.sh` — doit être vert. S'il signale la règle 3, le moteur
  a divergé de sa source : c'est l'affaire de `/harness-update`, pas de celle-ci.
- `./@@HARNESS@@/loop.sh --check` — le préflight refusera tant que `SPEC.md` et
  `TODO.md` sont les gabarits vides. **C'est le résultat attendu**, pas une
  panne : il prouve que le harness est bien revenu à l'état neuf.
- `git status` : ne doit montrer que la disparition des fichiers de campagne et
  l'apparition des gabarits.

## 6. Rendu

Ce qui a été effacé, ce qui a été conservé, où sont partis les journaux s'ils
ont été déplacés, et le commit d'archive (son sha court) qui permet de tout
retrouver. Puis la suite : `/new-harness-campaign` pour geler un nouvel
objectif, ou `/prepare-plan-to-harness-loop` pour transformer un plan existant
en tâches.
