# Objectif gelé — campagne « agent-fde »

> Ce fichier est IMMUABLE (son empreinte est vérifiée par `loop.sh` à chaque
> tour ; le réécrire arrête la campagne en code 2). Il définit le « fini ».
>
> ⚠ À REMPLIR AVANT DE LANCER LA BOUCLE. Un objectif flou produit des tours qui
> tournent en rond : chaque critère ci-dessous doit être vérifiable par une
> commande, pas par un jugement.

## Périmètre

Construire l'application **Agent FDE** : une application web auto-hébergée (FastAPI, un seul worker Uvicorn, front sans build, Docker + Caddy) qui mène un entretien de découverte via l'API Anthropic puis génère un dossier de projet complet pour l'agent IA demandé (niveaux POC, Équipe, Production).

Document de référence, gelé avec cet objectif : le pack `specs/` (entrée : `specs/AGENTS.md`, plan : `specs/12-plan-de-realisation.md`, définition de fini : `specs/13-definition-of-done.md`). Les specs font foi ; ce fichier ne les remplace pas.

Le travail se fait en 14 tâches `E0` à `E13`, une par étape du plan, dans l'ordre. Les étapes 0 à 9 se font **sans clé API** (faux client) ; les étapes 10 à 12 appellent la vraie API et ne sont jouées que si une clé a été fournie par l'humain (sinon : « en attente de clé », voir `BUGS.md`).

## Critères d'acceptation (tous nécessaires pour `COMPLETE`)

1. Toutes les cases de `TODO.md` sont cochées (E10 à E12 le sont aussi quand elles sont « en attente de clé », la consigne étant notée dans `PROGRESS.md`).
2. `TEST_CMD` passe : `.venv/bin/python -m pytest -m "not e2e" -q` et `.venv/bin/ruff check .` sortent en 0.
3. Le nombre de tests est **strictement supérieur** au départ (mesuré au lancement : à mesurer (`./harness/loop.sh --check`)) et ne baisse jamais.
4. Couverture de `backend/` d'au moins 80 % (`pytest --cov --cov-fail-under=80`, activé à l'étape 7 comme le prévoit le plan).
5. `docker compose up -d --build` démarre l'application (healthcheck `healthy`), `GET /api/health` répond `{"status":"ok",...}` (étape 9).
6. Aucun test n'appelle la vraie API Anthropic ; aucun secret dans le dépôt, l'image ou les logs.
7. Le `PROGRESS.md` de la racine existe, avec tableau des 14 étapes, décisions, écarts aux specs, blocages.
8. Chaque ligne de `specs/13-definition-of-done.md` est cochée avec sa preuve, ou son écart est documenté dans le `PROGRESS.md` de la racine.
9. Aucun fichier de `specs/` modifié (cf. `PROTECTED_FILES` de `project.sh`).

## Ce que « fini » ne couvre PAS (reste humain, voir `BUGS.md`)

Étapes 10 à 12 réelles (clé API et budget de tokens), recette visuelle du front dans un navigateur, déploiement sur le VPS et nom de domaine, `git push`, ouverture de la PR, tag `v1.0.0`.
