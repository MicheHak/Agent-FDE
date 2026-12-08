---
description: Reconfigure le harness pour une NOUVELLE campagne (objectif gelé, TODO neuf, archivage de l'ancien), sans toucher au moteur
argument-hint: [document de référence, ex. docs/PLAN-XX.md, ou une description de l'objectif]
---

Tu prépares le harness pour une nouvelle campagne. Document de référence proposé : `$ARGUMENTS` (si vide, demande : un plan, un audit, un ticket, ou une description de l'objectif).

## 0. Garde-fous

- `@@HARNESS@@/.lock` présent : une boucle tourne — STOP, ne touche à rien.
- Si la campagne actuelle n'est PAS terminée (cases non cochées dans `@@HARNESS@@/TODO.md`) : le dire, et n'écraser qu'avec un accord explicite (l'état abandonné restera dans git). Sinon, suggérer d'abord `/finish-harness-campaign` si la clôture n'a pas été faite.

## 1. Recueillir et durcir l'objectif

- L'objectif doit se traduire en critères d'acceptation **vérifiables par la boucle**, c'est-à-dire par une commande : la suite de tests verte, un compte de tests en hausse, une compilation sans avertissement. « Le code est plus propre » n'est pas un critère. Passe chaque élément par la grille de compatibilité de `/prepare-plan-to-harness-loop` (§1) : ce qui ne la passe pas va d'avance dans le « reste-à-faire humain » de `BUGS.md`, pas dans `TODO.md`.
- Toute décision ouverte se tranche MAINTENANT avec l'utilisateur (AskUserQuestion) — l'agent en boucle ne peut poser aucune question.

## 2. Archiver l'existant

Commiter l'état courant de `@@HARNESS@@/` avant toute réécriture : `git add @@HARNESS@@ && git commit -m "harness : clôture de la campagne <nom> avant réamorçage"`. C'est l'archive — pas de copie de fichiers à côté.

## 3. Réécrire les fichiers de pilotage

Les gabarits vierges sont dans `@@HARNESS@@/templates/` — partir de là plutôt que d'inventer un format.

- `SPEC.md` : le nouvel objectif GELÉ — périmètre, critères d'acceptation numérotés (dont le nombre de tests de départ : laisse « à mesurer (`./@@HARNESS@@/loop.sh --check`) » comme dans le gabarit, `--check` le scelle lui-même avant la première session), ce que « fini » ne couvre pas. Le sceau de l'ancien objectif (`@@HARNESS@@/logs/gel.sha`) se renouvelle de lui-même quand le titre de campagne du `TODO.md` change ; si tu gardes le même titre, supprime-le (`rm @@HARNESS@@/logs/gel.sha`), sinon la première session refusera en code 2.
- `TODO.md` : les nouvelles tâches, ordonnées (mêmes règles d'écriture que `/prepare-plan-to-harness-loop` §4).
- `PROGRESS.md`, `DECISIONS.md`, `BUGS.md` : repartir des gabarits vides, en posant D'AVANCE le reste-à-faire humain connu dans `BUGS.md`.
- `status.txt` : `IN_PROGRESS`.

## 4. Ajuster la configuration — dans `project.sh`, jamais dans `loop.sh`

- `PROTECTED_FILES` : `@@HARNESS@@/SPEC.md` + le nouveau document de référence gelé (le préflight exige que chaque fichier protégé EXISTE — retirer l'ancien s'il n'a plus de rôle).
- `PROJECT_NOTES` : les contraintes que l'agent doit connaître à chaque tour, si elles ont changé.
- `prompt.md` : remplacer les références au document de l'ancienne campagne par le nouveau. Ne change rien à la procédure elle-même.
- **`loop.sh` ne se touche pas** : il ne connaît aucun projet. Si un besoin semble l'exiger, c'est presque toujours un réglage manquant dans `project.sh` — et toute modification du moteur se valide par `./@@HARNESS@@/selftest.sh`.

## 5. Rendu

Périmètre et critères du nouvel objectif, nombre de tâches, restes humains posés dans `BUGS.md`, fichiers modifiés — puis rappeler : `/start-harness-loop --check` d'abord (préflight), `/start-harness-loop` ensuite.
