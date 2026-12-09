# AGENTS.md — Consignes pour le modèle qui implémente l'Agent FDE

Tu construis l'application décrite dans `specs/`. **Les specs font foi.** Tu n'as aucun autre contexte : tout ce qu'il faut savoir est dans ce dossier.

## Avant tout (première itération)

1. Lis `specs/README.md`, `specs/GLOSSAIRE.md`, `specs/00-vision.md`, `specs/02-architecture.md`.
2. Parcours `specs/12-plan-de-realisation.md` en entier une fois, pour voir où mène chaque étape.
3. Commence l'étape 0.

## Boucle de travail (chaque itération)

1. Lis `PROGRESS.md` : où en est-on, quelles décisions, quels blocages.
2. Prends **la première étape non cochée** de `specs/12-plan-de-realisation.md`. Une seule étape par itération.
3. Lis les fichiers listés sous **Lire** de cette étape, en entier.
4. Écris les tests listés sous **Tests**, puis le code jusqu'à ce qu'ils passent.
5. Exécute toutes les commandes sous **Vérifier**. Corrige jusqu'à ce qu'elles réussissent.
6. Mets à jour `PROGRESS.md` : coche l'étape, note les décisions et tout écart aux specs avec sa raison.
7. `git add -A && git commit -m "etape-NN: <titre>"`.
8. Termine l'itération. Ne commence pas l'étape suivante.

## Quand quelque chose coince

| Situation | Conduite |
|---|---|
| Deux specs se contredisent | Ordre de priorité : schémas JSON (`schemas/`) > spec détaillée du sujet (`04` à `07`, `14`, `15`) > plan (`12`) > autres documents. Noter le cas dans « Écarts aux specs » |
| Une spec est muette sur un détail | Choisir la solution la plus simple et la plus sûre, cohérente avec le reste ; la noter dans « Décisions » |
| Une commande de vérification échoue après 3 tentatives sérieuses | Noter le problème précis dans « Blocages » (commande, erreur, hypothèses), ne pas cocher l'étape, terminer l'itération |
| Un critère te paraît faux | Ne pas l'ignorer ni affaiblir le test : implémenter au plus près, noter le désaccord dans « Écarts aux specs » |
| Un outil manque dans l'environnement (Playwright, Docker…) | Suivre le repli prévu par l'étape ; sinon noter dans « Blocages » |
| Plafond de tokens atteint (étapes 10 à 12) | Arrêter l'exécution, consigner l'état, ne pas relever le plafond |

Ne jamais : supprimer ou affaiblir un test pour le faire passer, cocher une étape non vérifiée, modifier `specs/`.

## Règles

- **Aucun appel réel à l'API Anthropic dans les tests.** Faux client uniquement. La vraie clé ne sert qu'aux étapes 10 à 12.
- **Rien en dur** : prompts dans `backend/app/prompts/`, schémas d'outils, brief et blueprints dans `backend/app/resources/`.
- **Identifiants à l'identique** : noms d'outils, champs du brief, routes, types d'événements, variables d'environnement, messages d'erreur du validateur et des règles B1 à B4, textes de l'interface.
- **Un seul worker Uvicorn.** Verrous, sémaphore et tâches de fond sont en mémoire.
- **Sécurité** : tout chemin de fichier passe par `safe_rel_path` ; tout HTML issu de Markdown passe par DOMPurify ; aucun contenu de message ni secret dans les logs.
- **Lire `config.X` au moment de l'usage**, jamais `from config import X` (les tests modifient la configuration).
- Python typé, `ruff` propre, fonctions courtes ; commentaires et messages utilisateur en français, identifiants en anglais.
- Pas de dépendance hors de la liste de l'étape 0 sans justification dans « Décisions ».
- Front sans étape de build ni framework ; bibliothèques dans `frontend/vendor/`.
- Les prompts ne se modifient qu'aux étapes 11 et 12, dans `backend/app/prompts/`, avec une entrée dans « Réglages des prompts ».

## Pièges connus

- Retirer les préfixes `./` avec une boucle, **jamais** `lstrip("./")` (cela casserait `.env.example`).
- Chaque `tool_use` d'un message assistant reçoit son `tool_result` dans le message `user` suivant, dans le même ordre ; les blocs texte éventuels viennent **après** les `tool_result`.
- Jamais deux messages `user` consécutifs, jamais de message assistant au `content` vide.
- `cache_control` se pose sur une **copie** des messages, pas sur l'historique stocké.
- Garder une référence à chaque `asyncio.Task` créée.
- `asyncio.Lock` et `asyncio.Semaphore` se créent dans la boucle d'événements en cours (à la première utilisation), pas à l'import du module.
- SSE côté front : `fetch` + `getReader()`, pas `EventSource` (requête POST avec en-tête).
- Téléchargement du zip côté front : `fetch` + `Blob`, pas un lien direct (l'en-tête d'authentification serait absent).
- Caddy : `flush_interval -1`, sinon le flux arrive en un bloc.
- Monter les fichiers statiques **après** les routes `/api`.
- Conteneur en lecture seule : n'écrire que dans `DATA_DIR` et `/tmp`.

## Terminé

Le projet est terminé quand `specs/13-definition-of-done.md` est entièrement coché, ou que chaque ligne non cochée a son écart documenté dans `PROGRESS.md`.
