---
description: Arrête la boucle du harness selon le besoin — --pause (finir et vérifier le tour), --stop (laisser l'agent finir, sans vérifier), --stop-now (interrompre l'agent) — puis sauve le travail
---

Tu arrêtes la boucle autonome du harness. Trois commandes, trois sens fixés (moteur ≥ 2.0.0) : par défaut `--pause` (le tour finit, est vérifié et sauvegardé) ; `--stop` si l'utilisateur veut juste que ça s'arrête après l'agent en cours, sans vérification ; `--stop-now` s'il veut interrompre l'agent tout de suite.

## 1. Constater

- `@@HARNESS@@/.lock` : présent ou non. Absent = rien à arrêter, dis-le et propose `/harness-status`.
- Présent : lis `@@HARNESS@@/.lock/info` — `pid=` (le chef, celui qu'on arrête), `branche=`, `depuis=`, `session=`. `kill -0 <pid>` dit si la boucle est vivante. Ne cherche PAS la boucle dans `ps` : les sous-shells de `loop.sh` portent la même ligne de commande, et un filtre sur `claude -p` se trouve lui-même.
- Annonce ce que tu as trouvé (PID, branche, heure de départ, vivante ou non) et demande confirmation avant d'arrêter quoi que ce soit.

## 2. Arrêter

- `./@@HARNESS@@/loop.sh --pause` : la boucle finit le tour, le vérifie, le sauvegarde si vert, puis sort en code 0 sans nouveau tour. Le monitor montre `pausing`. C'est le défaut.
- `./@@HARNESS@@/loop.sh --stop` : la boucle laisse l'agent en cours finir, puis sort en code 130 SANS vérifier ce tour ; c'est une demande par fichier (`.lock/stop`), lue à ses points de contrôle, jamais un signal. Le travail restant se sauve à l'étape 3.
- `./@@HARNESS@@/loop.sh --stop-now` : interruption immédiate de l'agent de cette boucle (par son PID, jamais par le nom du CLI), verrou rendu, code 130. Le travail interrompu se sauve à l'étape 3.
- Si la boucle sort en **18**, ou si `@@HARNESS@@/logs/stop-unconfirmed` existe : l'arrêt d'un processus n'a pas pu être confirmé (Windows sans `taskkill`, ou trop lent). Lis les PID du marqueur, vérifie qu'ils sont éteints (`tasklist //FI "PID eq <winpid>"`, ou `kill -0`), arrête-les s'il le faut, puis `./@@HARNESS@@/loop.sh --confirm-stopped`. Tant que le marqueur existe, ni `--rescue` ni relance.
- Si le PID est mort (verrou orphelin), `./@@HARNESS@@/loop.sh --stop` le dit et lève le verrou.
- Vérifier après coup que `@@HARNESS@@/.lock` a disparu. S'il reste alors que le PID est mort : `./@@HARNESS@@/loop.sh --stop` une seconde fois le lève.

## 3. Récupérer le travail du tour interrompu

`git status --porcelain` : si l'arbre est sale, le tour a été coupé avant son commit. Deux voies :

- `./@@HARNESS@@/loop.sh --rescue` : joue les tests et commite le travail SI et seulement s'ils sont verts, sans consommer de quota. C'est la voie normale.
- Tests rouges : ne rien commiter. Laisser tel quel — le premier tour de la prochaine session sait reprendre un chantier ouvert (étape 0 de `prompt.md`) — ou `git checkout -- .` pour repartir propre, au choix de l'utilisateur.

## 4. Bilan

Dernières lignes de `@@HARNESS@@/PROGRESS.md` et de `@@HARNESS@@/logs/loop.log`, commits produits pendant la session. Rappelle que `/start-harness-loop` reprendra exactement où la campagne s'est arrêtée, et mentionne `FINISH_HINT` de `project.sh` s'il est renseigné (ce qu'il reste à relancer à la main).
