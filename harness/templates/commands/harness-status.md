---
description: Tableau de bord de la campagne du harness — lecture seule, diagnostic si la boucle s'est arrêtée en erreur
---

Tu rends compte de l'état de la campagne du harness. **Strictement en lecture seule** : tu ne lances rien, ne modifies rien, ne tues aucun processus.

## 1. Collecte

- Lis d'abord `@@HARNESS@@/logs/runtime.state` et `@@HARNESS@@/logs/heartbeat`. Un état terminal donne le motif et le code ; un heartbeat vieux de plus de 20 s avec `@@HARNESS@@/.lock` présent signifie **exécution interrompue / verrou orphelin**, jamais « réfléchit encore ». Pour une ancienne version sans ces fichiers, replie-toi sur `.lock/info` et `kill -0 <pid>`. La levée se fait via `/stop-harness-loop`.
- `git branch --show-current` comparé à `branche=` du verrou : différents = quelqu'un a changé de branche dans ce répertoire pendant la campagne — la boucle s'arrêtera (ou s'est arrêtée) en code 12.
- `@@HARNESS@@/logs/loop.log` — c'est ce que la BOUCLE a décidé (sauvetages, verdict de la suite après chaque tour, rejeux d'API, reprises de session, motif d'arrêt). Le bandeau `═══ session … ═══` délimite les sessions : lis la dernière.
- `@@HARNESS@@/status.txt` ; compte des cases de `@@HARNESS@@/TODO.md` (cochées / total, par section s'il y en a) ; dernières lignes de `@@HARNESS@@/PROGRESS.md` ; `@@HARNESS@@/BUGS.md` ; `@@HARNESS@@/DECISIONS.md`.
- Dernier log d'agent : le `@@HARNESS@@/logs/turn-N*.log` le plus récent — ses ~30 dernières lignes. La ligne `HARNESS_RESULT` donne le motif d'arrêt, le fournisseur, les appels d'outils, les jetons et le coût lorsqu'il existe.
- `@@HARNESS@@/logs/turns.tsv` : une ligne par tentative. Les lignes `SANS-TEST` marquent les commits de code produit sans test neuf — la file de relecture humaine ; les lignes `AUDIT` portent le verdict de l'examen de chaque tour (`task=… examen=1/3 retouches=4 verdict=… reviewers=codex+claude`). `reviewers=` identifie donc l'IA, ou les deux IA, qui ont rendu l'avis.
- `@@HARNESS@@/logs/audit.tsv` : l'EXAMEN, tâche par tâche — combien de tours d'examen elle a coûtés et combien de retouches y ont été trouvées à chacun. Une tâche à plusieurs tours d'examen, ou un examen `ABANDONED` dans `loop.log` (retouches non corrigées, consignées dans `BUGS.md`), est ce qui mérite une relecture humaine en premier.
- Commits de la campagne : `git log --oneline` filtré sur les identifiants de tâche. `git status --porcelain` : chantier ouvert (tour coupé) ?

## 2. Rendu

Un tableau de bord bref : statut global (jamais lancée / EN COURS avec processus vivant / arrêtée / COMPLETE), progression (n cochées / total), derniers événements, défauts découverts, chantier ouvert éventuel, coût cumulé si `loop.log` le donne.

## 3. Diagnostic si la boucle s'est arrêtée

Si `loop.log` ou le dernier log se termine par une ligne `❌`, ou que le verrou est orphelin, identifie la cause et la marche à suivre. Le tableau complet des codes de sortie est au §4 de `/start-harness-loop` ; en résumé : fichier protégé réécrit → `git checkout --` ; tests ou tâches disparus → inspecter le dernier commit ; 3 tours sans commit → la tâche est bloquée ou ambiguë (la découper, ou la passer en « humain » dans `BUGS.md`) ; suite rouge deux tours → jouer `TEST_CMD` à la main.

## 4. Actions possibles

Termine par ce qui a du sens selon l'état : `/start-harness-loop` (lancer ou reprendre — la boucle repart où elle s'était arrêtée), `/stop-harness-loop` (arrêter proprement), `/finish-harness-campaign` (si tout est coché), `/prepare-plan-to-harness-loop` (ajouter un lot de tâches).
