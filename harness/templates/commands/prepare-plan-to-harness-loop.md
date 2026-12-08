---
description: Convertit un plan ou un document de référence en lot de tâches compatibles avec la boucle du harness
argument-hint: <chemin du document, ex. docs/PLAN-XX.md>
---

Tu convertis un document du dépôt (plan, audit, ticket) en lot de tâches exécutables par la boucle autonome du harness. Document visé : `$ARGUMENTS` (si vide : liste les candidats plausibles du dépôt et demande lequel préparer).

## 0. Garde-fous avant tout

- Si `@@HARNESS@@/.lock` existe : une boucle tourne — ne modifie AUCUN fichier de `@@HARNESS@@/`. STOP.
- Lis, dans l'ordre : le document visé, `@@HARNESS@@/SPEC.md`, `@@HARNESS@@/prompt.md`, `@@HARNESS@@/TODO.md` — les `CLAUDE.md` (racine et `@@HARNESS@@/`, s'ils existent) sont chargés automatiquement, ne les relis pas. Le format et les invariants du harness font foi (`@@HARNESS@@/README.md`).
- ⚠ Vérifie que le document n'est pas caduc ou déjà livré (encadré de tête, journal du dépôt, git log) AVANT de convertir quoi que ce soit.

## 1. La grille de compatibilité

Une étape est COMPATIBLE harness seulement si TOUTES ces conditions tiennent :

- c'est une modification de code, de tests ou de documentation DU DÉPÔT ;
- elle est vérifiable dans le tour même par les commandes de `@@HARNESS@@/project.sh` (`BUILD_CMD` puis `TEST_CMD`) — idéalement par un test qui échoue sans le changement et passe avec ;
- elle tient en un tour d'agent — sinon découpe-la en sous-tâches qui tiennent chacune en un tour ;
- elle ne laisse pas la suite ROUGE derrière elle : la preuve (le test qui échoue) et le correctif qui la verdit vont dans la MÊME tâche. Isoler « écrire le test qui échoue » dans sa propre tâche fait commiter une suite rouge — la boucle y voit une régression, impose sa réparation au tour suivant avant toute nouvelle tâche, et arrête la campagne si elle dure deux tours ;
- aucune décision produit non tranchée dedans : une tâche n'est jamais un choix ouvert ;
- aucun appel réseau, aucune publication, aucune commande qui facture, aucune interaction avec une application lancée ;
- elle ne touche aucun fichier de `PROTECTED_FILES` ni de `BOM_REQUIRED_FILES` (`project.sh`).

Tout le reste est HUMAIN : décisions, commandes réseau et de release, vérifications manuelles, recettes à l'œil.

## 2. Trancher les décisions d'abord

Extrais toutes les décisions en attente du document (sections « décisions », options a/b/c, arbitrages ouverts). Fais-les trancher par l'utilisateur (AskUserQuestion) AVANT d'écrire la moindre tâche, et consigne chaque choix dans le document lui-même (encadré « Décision du <date> : … »). L'agent en boucle ne peut poser aucune question : une tâche qui embarque un choix ouvert le fera décider à sa place.

## 3. Trier et rendre le verdict

Classe chaque étape : compatible / humaine. Présente le tri AVANT d'écrire :

- Si RIEN n'est compatible (cas des documents purement opérationnels) : dis-le, propose l'exécution interactive en session normale, et n'écris RIEN.
- Sinon, demande confirmation d'écrire le lot. Si `TODO.md` contient déjà des tâches non cochées d'une autre campagne, signale que les nouvelles passeront APRÈS (l'ordre est contractuel) et propose d'attendre la fin de la campagne en cours.

## 4. Écrire le lot (après accord seulement)

- **`@@HARNESS@@/TODO.md`** : ajoute une section À LA FIN, sans modifier ni supprimer aucune ligne existante (invariant de la boucle : le nombre de cases ne descend jamais). En-tête indiquant le document de référence et le § à lire. Tâches numérotées avec un identifiant court et unique. Chaque ligne est **autoportante** : le § précis, les fichiers touchés, le critère de vérification (le test). Si le lot change un comportement observable, la première tâche est l'amendement de la documentation de décisions du projet.
- **Marqueur `[P]`** : pose-le sur les tâches d'un même groupe qui sont réellement INDÉPENDANTES — aucun fichier en commun, aucune qui suppose le résultat d'une autre. Elles pourront être menées de front par `/harness-parallel` (un `git worktree` chacune). C'est ICI, au planning, que l'indépendance se juge — le chef de chantier fait confiance au marqueur. Deux tâches `[P]` qui se touchent partent en conflit et sont repayées : dans le doute, pas de `[P]`. Une case sans `[P]` est une barrière : tout ce qui précède s'intègre avant elle.
- **`@@HARNESS@@/BUGS.md`** : ajoute les étapes humaines dans « Reste-à-faire humain », avec renvoi au document — la boucle ne doit PAS les traiter.
- **`@@HARNESS@@/SPEC.md`** : n'y touche QUE si la campagne n'a pas commencé (`PROGRESS.md` encore vide) ET avec l'accord explicite de l'utilisateur. Si la campagne a déjà tourné : n'y touche pas — le critère « toutes les cases cochées » couvre mécaniquement le nouveau lot ; note-le dans le rapport.
- Optionnel (le proposer) : ajouter le document à `PROTECTED_FILES` dans `@@HARNESS@@/project.sh`, pour qu'il soit gelé par empreinte pendant la campagne.

## 5. Rapport final

Un tableau en trois parties : tâches ajoutées (avec leur critère de vérification) / restes humains consignés dans `BUGS.md` / décisions tranchées et où elles sont consignées. Rappelle que la campagne se lance ensuite avec `/start-harness-loop`.
