# Sécurité — revue des menaces

Revue de l'étape 13 : une ligne par menace de `specs/08-securite-garde-fous.md`, avec sa preuve (test, ou extrait d'un fichier du dépôt). `tests/test_securite.py` vérifie que chaque preuve citée existe.

| # | Menace | Mesure | Preuve |
|---|---|---|---|
| M1 | Accès non autorisé | Mot de passe comparé en temps constant, 5 tentatives par minute et par IP, sur `/api/login` comme sur l'en-tête `X-Access-Token` de toutes les routes privées, avertissement au démarrage s'il est vide | `tests/test_api.py::test_auth`, `tests/test_api.py::test_login_rate_limit`, `tests/test_api.py::test_token_header_shares_login_rate_limit`, `tests/test_securite.py::test_startup_warns_without_password`, `backend/app/main.py` contient `hmac.compare_digest` |
| M2 | Traversée de chemin | `safe_rel_path` : chemins relatifs, résolus dans `output/` | `tests/test_tools.py::test_safe_rel_path_rejects`, `tests/test_tools.py::test_symlink_outside_output_is_rejected`, `tests/test_api.py::test_bad_input_and_not_found` |
| M3 | Secrets dans le dossier généré | Règles V5 et V6, écriture de `.env` refusée, aucun secret demandé en entretien | `tests/test_validator.py::test_v5_secret`, `tests/test_validator.py::test_v6_env_file`, `tests/test_tools.py::test_safe_rel_path_rejects`, `backend/app/prompts/discovery-system.md` contient `**Ne demande jamais** de clé API` |
| M4 | Injection de prompt | Outils limités aux fichiers de `output/`, ni réseau ni shell ; outil inconnu refusé | `tests/test_tools.py::test_unknown_tool`, `tests/test_discovery.py::test_unknown_tool_and_invalid_level` |
| M5 | XSS par le Markdown | DOMPurify, Mermaid `strict`, CSP `script-src 'self'` | `tests/e2e/test_ui.py::test_e8_no_script_injection`, `frontend/app.js` contient `DOMPurify.sanitize(marked.parse(text))`, `frontend/app.js` contient `securityLevel: "strict"`, `Caddyfile` contient `script-src 'self';` |
| M6 | Épuisement de budget | Plafonds de tours, de tokens et de constructions simultanées ; 6 appels au plus par tour d'entretien ; coût visible | `tests/test_build.py::test_max_turns`, `tests/test_build.py::test_token_budget`, `tests/test_build.py::test_queue`, `tests/test_discovery.py::test_at_most_six_calls`, `tests/test_api.py::test_cost_when_prices_are_set` |
| M7 | Gros messages | 20 000 caractères par message, `MAX_FILES`, `MAX_FILE_BYTES` | `tests/test_api.py::test_bad_input_and_not_found`, `tests/test_tools.py::test_max_files`, `tests/test_tools.py::test_max_file_bytes` |
| M8 | Fuite de la clé Anthropic | Clé en variable d'environnement seulement, détails d'erreur ni journalisés ni renvoyés, `.env` hors de l'image | `tests/test_llm.py::test_check_models`, `tests/test_api.py::test_internal_error_is_generic`, `tests/test_api.py::test_config_fields_and_demo_mode`, `.dockerignore` contient `.env` |
| M9 | Interception réseau | HTTPS par Caddy (certificat automatique pour un nom de domaine) et HSTS | `Caddyfile` contient `Strict-Transport-Security "max-age=31536000; includeSubDomains"`, `tests/test_deploy.py::test_caddyfile_matches_reference` |
| M10 | Mode démo en production | `FDE_FAKE_LLM` ignoré avec un mot de passe ; bandeau en mode démo | `tests/test_api.py::test_config_fields_and_demo_mode`, `frontend/app.js` contient `Mode démonstration : réponses simulées.` |
| M11 | Conservation illimitée | `RETENTION_DAYS`, purge quotidienne, suppression par projet | `tests/test_storage.py::test_purge_older_than`, `tests/test_api.py::test_lifespan_recovers_purges_and_checks_models`, `tests/test_storage.py::test_delete` |

Côté utilisateur, M11 est décrite dans la section « Données » du [README](../README.fr.md).

## Limites connues

- Atelier : le flux `build/events` transmet le texte des fichiers pendant leur écriture (trames `writing`). Il reste derrière le mot de passe, comme l'aperçu des fichiers ; ce texte n'est ni journalisé ni enregistré ailleurs que dans le dossier.
- La limite de débit compte par adresse IP : un attaquant qui dispose de nombreuses adresses peut multiplier les essais. Choisir un mot de passe long.
- En-têtes et conteneur (UID 1000, lecture seule) : vérifiés sur les fichiers de configuration seulement, pas sur une instance Docker démarrée (voir « Blocages » de `PROGRESS.md`).
- Avec `DOMAIN=:80`, Caddy sert en HTTP sans chiffrement : réservé aux essais locaux.
