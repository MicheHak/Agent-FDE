# 11 — Déploiement sur VPS et exploitation

## Cible

- VPS Linux (Debian 12 ou Ubuntu 24.04), 2 vCPU, 2 Go de RAM, 20 Go de disque : la charge de calcul est chez Anthropic.
- Docker Engine avec le plugin Compose v2.
- Un nom de domaine pointant vers l'IP du VPS (enregistrement A, et AAAA si IPv6) pour le HTTPS automatique.

## Services Compose

| Service | Image | Ports publiés | Volumes |
|---|---|---|---|
| `app` | construite depuis `backend/Dockerfile` (contexte : racine du dépôt) | aucun (8000 interne) | `fde_data:/data` |
| `caddy` | `caddy:2` | `80`, `443`, `443/udp` | `./Caddyfile` (lecture seule), `caddy_data`, `caddy_config` |

Fichiers de référence à reprendre : `reference/docker-compose.yml`, `reference/Caddyfile`, `reference/Dockerfile`, `reference/.env.example`.

## Variables d'environnement

Toutes lues dans `config.py`. « .env.example » indique si la variable figure dans ce fichier.

| Variable | Défaut | .env.example | Rôle |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | — | Oui | Clé API Anthropic (obligatoire hors mode démo) |
| `ACCESS_PASSWORD` | vide | Oui | Mot de passe de l'interface ; vide = accès libre (avertissement dans les logs) |
| `DOMAIN` | — | Oui | Lu par Caddy uniquement ; `:80` pour un essai sans HTTPS |
| `MODEL_DISCOVERY` | `claude-sonnet-5-5` | Oui | Modèle de l'entretien |
| `MODEL_BUILD` | `claude-opus-5-5` | Oui | Modèle de construction |
| `DISCOVERY_MAX_TOKENS` | `8000` | Oui | Sortie max par appel en découverte |
| `BUILD_MAX_TOKENS` | `16000` | Oui | Sortie max par appel en construction |
| `MAX_BUILD_TURNS` | `90` | Oui | Tours max d'une construction |
| `MAX_BUILD_TOKENS_TOTAL` | `2000000` | Oui | Budget de tokens non mis en cache par construction |
| `MAX_CONCURRENT_BUILDS` | `2` | Oui | Constructions simultanées |
| `MAX_FILES` | `150` | Oui | Fichiers max par dossier |
| `MAX_FILE_BYTES` | `250000` | Oui | Taille max d'un fichier généré |
| `COMPACT_CHARS` | `350000` | Oui | Seuil de compaction de l'historique |
| `RETENTION_DAYS` | `0` | Oui | Purge des projets inactifs (0 = jamais) |
| `LOG_LEVEL` | `INFO` | Oui | Niveau de log |
| `PRICE_INPUT_PER_MTOK`, `PRICE_OUTPUT_PER_MTOK`, `PRICE_CACHE_READ_PER_MTOK`, `PRICE_CACHE_WRITE_PER_MTOK` | vide | Oui | Tarifs pour le coût estimé |
| `DATA_DIR` | `/data` | Non (fixé par l'image) | Dossier des sessions ; `./.data` en développement |
| `FRONTEND_DIR` | `/srv/frontend` | Non (fixé par l'image) | Dossier du front ; `./frontend` en développement |
| `FDE_FAKE_LLM` | vide | Non (développement) | `1` = mode démo, ignoré si `ACCESS_PASSWORD` est défini |

Lecture tolérante : un entier invalide retombe sur le défaut avec un log `WARNING`.

## Démarrage de l'application (lifespan)

Dans cet ordre :
1. Configurer les logs ; log `app.start`.
2. Créer `DATA_DIR/sessions` si absent.
3. `storage.recover_interrupted()`.
4. Mode démo ? (`FDE_FAKE_LLM=1` et pas de mot de passe) → installer `DemoClient`, `models_ok = null`.
5. Sinon, si `ANTHROPIC_API_KEY` est vide ou vaut `CHANGE_ME` → log `ERROR`, `models_ok = false` (l'app démarre quand même pour afficher le bandeau).
6. Sinon lancer en tâche de fond la vérification des deux modèles (`client.models.retrieve`) → `models_ok` ; ne bloque pas le démarrage.
7. Avertissement si `ACCESS_PASSWORD` est vide.
8. Lancer la tâche de purge : au démarrage puis toutes les 24 h, si `RETENTION_DAYS > 0`, supprimer les sessions dont `updated_at` est plus ancien et dont la phase n'est pas `building` ; log `purge.done`.

À l'arrêt : annuler la purge, la vérification et les constructions en cours.

## Installation (texte à reprendre dans le README)

```bash
# 1. Sur le VPS : installer Docker
curl -fsSL https://get.docker.com | sh

# 2. Récupérer le projet
git clone <dépôt> fde-agent && cd fde-agent

# 3. Configurer
cp .env.example .env && nano .env     # ANTHROPIC_API_KEY, ACCESS_PASSWORD, DOMAIN

# 4. Lancer
docker compose up -d --build

# 5. Vérifier
docker compose ps && curl -s https://<domaine>/api/health
```

Pare-feu recommandé : `ufw allow 22,80,443/tcp && ufw allow 443/udp && ufw enable`.

## Exploitation

| Action | Commande |
|---|---|
| Logs | `docker compose logs -f app` |
| Mise à jour | `git pull && docker compose up -d --build` |
| Redémarrage | `docker compose restart app` (les constructions en cours passent en erreur reprenable) |
| Sauvegarde | `./scripts/backup.sh` |
| Sauvegarde quotidienne | `crontab -e` puis `15 3 * * * cd /chemin/fde-agent && ./scripts/backup.sh >> backups/backup.log 2>&1` |
| Restauration | `docker compose stop app && docker run --rm --volumes-from "$(docker compose ps -aq app)" -v "$PWD/backups:/backup" alpine sh -c "rm -rf /data/* && tar xzf /backup/<archive>.tgz -C /data && chown -R 1000:1000 /data" && docker compose start app` |
| Retour arrière | `git checkout <tag précédent> && docker compose up -d --build` |

### `scripts/backup.sh`

```bash
#!/usr/bin/env bash
# Sauvegarde le volume de données dans ./backups, garde les 14 dernières archives.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p backups
stamp=$(date +%Y%m%d-%H%M%S)
docker run --rm --volumes-from "$(docker compose ps -aq app)" -v "$PWD/backups:/backup" alpine \
  tar czf "/backup/fde-data-$stamp.tgz" -C /data .
ls -1t backups/fde-data-*.tgz | tail -n +15 | xargs -r rm --
echo "Sauvegarde : backups/fde-data-$stamp.tgz"
```

Un conteneur `alpine` temporaire monte les volumes du conteneur `app` (qui doit exister, démarré ou arrêté) et écrit l'archive dans `backups/`. `backups/` est dans `.gitignore`.

## Intégration continue de l'application — `.github/workflows/ci.yml`

Déclenchée sur `push` et `pull_request`. Un job `test` (Python 3.12) : installer `backend/requirements.txt` et `requirements-dev.txt`, `ruff check .`, `pytest --cov --cov-fail-under=80` (les tests e2e Playwright sont exclus par un marqueur `e2e`). Un job `docker` : `docker compose build`. Aucune clé API en CI : aucun test n'appelle l'API réelle.

## Points d'attention

- **Un seul worker Uvicorn** (`--workers 1`).
- Caddy : `flush_interval -1`, sinon le streaming arrive en bloc.
- Conteneur en lecture seule : l'application n'écrit que dans `DATA_DIR` et `/tmp`.
- Une construction dure de 5 à 30 minutes selon le niveau ; elle tourne en tâche de fond, sans dépendre d'une requête HTTP.
