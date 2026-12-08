# 09 — Observabilité et journalisation (application FDE)

## Logs

- Format : une ligne JSON par événement, sur stdout (lu par `docker compose logs`).
- Champs communs : `ts` (ISO 8601 UTC), `level`, `logger`, `msg`.
- Champs contextuels selon le cas : `session_id`, `phase`, `turn`, `tool`, `path`, `tokens_in`, `tokens_out`, `cache_read`, `duration_ms`, `model`.
- Niveau réglable par `LOG_LEVEL` (défaut `INFO`).
- Rotation : gérée par Docker (`logging.driver: json-file`, `max-size: 10m`, `max-file: 5`).

### Ne jamais logger
- La clé API, le mot de passe d'accès, l'en-tête `X-Access-Token`.
- Le contenu complet des messages utilisateur ou des fichiers générés (seulement leur taille). Les messages peuvent contenir des données personnelles.

### Événements à logger

| `msg` | Niveau | Champs |
|---|---|---|
| `app.start` | INFO | version, modèles, `auth_enabled`, `demo_mode`, `retention_days` |
| `app.models_check` | INFO ou ERROR | modèle, résultat |
| `purge.done` | INFO | nombre de sessions supprimées |
| `auth.failed` | WARNING | IP |
| `session.created` / `session.deleted` | INFO | `session_id` |
| `discovery.call` | INFO | `session_id`, `tokens_in`, `tokens_out`, `cache_read`, `duration_ms`, `stop_reason` |
| `discovery.error` | ERROR | `session_id`, type d'exception, trace |
| `discovery.level` | INFO | `session_id`, `level` |
| `discovery.build_started` | INFO | `session_id`, `level`, `project_name` |
| `discovery.brief_invalid` | INFO | `session_id`, nombre d'erreurs |
| `build.turn` | INFO | `session_id`, `turn`, `tokens_in`, `tokens_out`, `cache_read`, `duration_ms`, `stop_reason` |
| `build.tool` | DEBUG | `session_id`, `tool`, `path`, octets, `is_error` |
| `build.compacted` | INFO | `session_id`, taille avant / après |
| `build.finalize_rejected` | INFO | `session_id`, nombre d'erreurs, règles en échec |
| `build.done` | INFO | `session_id`, nb de fichiers, tours, tokens totaux, durée totale |
| `build.error` | ERROR | `session_id`, type d'exception, trace |
| `download` | INFO | `session_id`, taille du zip |

## Journal d'activité visible (`session.events`)

Journal fonctionnel affiché dans l'interface, distinct des logs techniques : `file`, `note`, `level`, `build`, `done`, `error`. Conservé dans la session (300 derniers).

## Suivi des coûts

- `session.usage` cumule les tokens (entrée, sortie, lecture et écriture de cache) de toutes les phases.
- Affiché dans l'en-tête de l'interface.
- Coût estimé `cost_usd` (dans la vue de session) : calculé seulement si les quatre variables `PRICE_INPUT_PER_MTOK`, `PRICE_OUTPUT_PER_MTOK`, `PRICE_CACHE_READ_PER_MTOK`, `PRICE_CACHE_WRITE_PER_MTOK` sont des nombres ; sinon `null`. Formule : `(input_tokens × PRICE_INPUT + output_tokens × PRICE_OUTPUT + cache_read_input_tokens × PRICE_CACHE_READ + cache_creation_input_tokens × PRICE_CACHE_WRITE) / 1 000 000`, arrondi à 2 décimales. Les tarifs ne sont pas codés en dur car ils changent ; un seul jeu de tarifs s'applique aux deux modèles (estimation volontairement simple : y mettre les tarifs du modèle de construction, qui domine le coût).
- `input_tokens` de l'API ne compte pas les tokens lus ou écrits en cache : les quatre compteurs s'additionnent sans double compte.

## Métriques (hors v1 — ne pas implémenter)

Endpoint `GET /api/metrics` (protégé par le jeton) au format Prometheus :
- `fde_sessions_total{phase}`
- `fde_builds_total{result="done|error"}`
- `fde_tokens_total{phase, kind}`
- `fde_build_duration_seconds` (histogramme)
- `fde_finalize_rejections_total`

## Indicateurs à suivre dans le temps

| Indicateur | Source | Utilité |
|---|---|---|
| Taux de `finalize` accepté du premier coup | `build.finalize_rejected` / `build.done` | Qualité du prompt de construction |
| Règles du validateur les plus souvent en échec | `build.finalize_rejected` | Ajuster le prompt ou le blueprint |
| Tokens moyens par niveau | `build.done` | Coût par dossier |
| Taux de lecture du cache | `cache_read` / `tokens_in` | Efficacité du cache de prompt |
| Durée moyenne de construction | `build.done` | Expérience utilisateur |

## Disponibilité et sauvegarde

| Sujet | Mise en œuvre v1 |
|---|---|
| Santé du conteneur | `HEALTHCHECK` Docker sur `/api/health` ; `restart: unless-stopped` |
| Surveillance externe | Le README recommande un moniteur HTTP externe (UptimeRobot, Uptime Kuma…) sur `https://<domaine>/api/health`, intervalle 5 min |
| Sauvegarde | `scripts/backup.sh` : archive horodatée du volume de données, rotation sur 14 archives ; ligne `cron` quotidienne fournie dans le README |
| Restauration | Procédure dans le README, testée à l'étape 12 |
| Plafond de dépenses | Rappel dans le README : configurer une limite mensuelle dans la console Anthropic |
