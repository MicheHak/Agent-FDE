# 07 — Blueprints : contenu du dossier généré selon le niveau

Le blueprint est la liste des fichiers obligatoires par niveau, avec une description de leur contenu. Il est :
- rendu en Markdown et ajouté au prompt système de construction (`blueprints.render(level)`) ;
- utilisé par le **validateur** appelé dans `finalize`.

Les niveaux sont cumulatifs : `equipe` = `poc` + ses ajouts ; `production` = `equipe` + ses ajouts.

Les mêmes données existent sous forme structurée dans `schemas/blueprints.json` : l'implémentation DOIT les charger depuis ce fichier plutôt que de les recopier dans le code.

## Niveau `poc`

### Documentation
| Fichier | Contenu attendu |
|---|---|
| `README.md` | Présentation en 5 lignes, prérequis, **déploiement en 5 commandes maximum**, configuration, utilisation, commandes `make`, structure du dossier |
| `docs/00-synthese.md` | Synthèse exécutive : problème, solution, périmètre (fait / ne fait pas), gains attendus, **À compléter par le client**, prochaines étapes |
| `docs/01-cadrage.md` | Contexte, objectifs, KPI (valeur actuelle → cible, méthode de mesure), gain estimé, utilisateurs, hypothèses, questions ouvertes |
| `docs/02-process-mapping.md` | Processus actuel (as-is) et cible (to-be) en Mermaid avec un couloir par acteur ; tableau des étapes (acteur, outil, durée, douleur) ; étapes classées automatisées / assistées / humaines |
| `docs/03-architecture.md` | Schéma d'architecture ; diagramme de séquence d'une exécution type ; choix du modèle et justification ; tableau des outils de l'agent (nom, entrée, sortie, niveau de risque, validation humaine) ; mémoire et état ; humain dans la boucle ; permissions (moindre privilège) ; gestion des erreurs (tentatives, délais, idempotence) |
| `docs/04-evaluations.md` | Stratégie, composition du jeu de test, grille du juge, seuils, comment lancer et lire les rapports |
| `docs/05-garde-fous.md` | Entrées, outils, validation humaine, limites de coût et de tours, injection de prompt, données personnelles |
| `docs/06-observabilite.md` | Logs, journal d'audit, métriques exposées, tableau de bord et alertes recommandés |
| `docs/07-deploiement.md` | Prérequis du serveur, installation pas à pas, tableau de toutes les variables d'environnement, mise à jour, sauvegarde, retour arrière |

### Code et configuration
| Fichier | Contenu attendu |
|---|---|
| `prompts/system.md` | Prompt système de l'agent : rôle, objectifs, règles, outils, format de sortie, refus et escalade |
| `app/main.py` | Point d'entrée (API ou worker selon le canal), `/health`, `/metrics` |
| `app/config.py` | Configuration typée (pydantic-settings), toutes les variables de `.env.example` |
| `app/agent.py` | Boucle d'agent avec tool use, limites de tours et de tokens, journal d'audit |
| `app/tools.py` | Outils de l'agent, avec modes `mock` / `live` pour les intégrations externes |
| `app/guardrails.py` | Garde-fous (voir `prompts/build-system.md`) |
| `app/logging_config.py` | Logs JSON, `run_id`, masquage des données personnelles |
| `app/observability.py` | Métriques, coût, intégration optionnelle Langfuse / OpenTelemetry |
| `requirements.txt` | Dépendances épinglées |
| `evals/dataset.jsonl` | ≥ 10 cas |
| `evals/run_evals.py` | Exécution, vérifications, juge LLM, rapport, code de sortie |
| `.env.example` | Toutes les variables, commentées, `CHANGE_ME` pour les secrets |
| `Dockerfile` | Multi-étapes, non-root, `HEALTHCHECK` |
| `docker-compose.yml` | Service(s), volumes nommés, `env_file: .env`, `restart: unless-stopped` |
| `Makefile` | Cibles : `up`, `down`, `logs`, `test`, `eval`, `shell` |
| `.gitignore`, `.dockerignore` | Excluent `.env`, données, rapports |

## Ajouts niveau `equipe`

| Fichier | Contenu attendu |
|---|---|
| `docs/08-runbook.md` | Incidents fréquents (symptôme → diagnostic → résolution), qui contacter, procédures de redémarrage et de retour arrière |
| `docs/09-risques.md` | Matrice des risques : probabilité × impact (1–5), score, mitigation, responsable, statut |
| `docs/10-raci.md` | Parties prenantes et matrice RACI sur les activités clés (conception, validation, exploitation, évolution) |
| `tests/test_guardrails.py` | Tests unitaires des garde-fous (injection, taille, masquage, liste blanche, validation humaine) |
| `tests/test_tools.py` | Tests des outils en mode `mock` |
| `.github/workflows/ci.yml` | Lint (ruff), tests, construction de l'image Docker, évaluations sur un échantillon |
| `CHANGELOG.md` | Version initiale 0.1.0 |
| `evals/dataset.jsonl` | ≥ 20 cas (remplace le minimum poc) |

## Ajouts niveau `production`

| Fichier | Contenu attendu |
|---|---|
| `docs/11-conformite.md` | RGPD : base légale, minimisation, durées de conservation, droits des personnes, sous-traitants (dont le fournisseur du modèle), AIPD si nécessaire. AI Act : classification du cas d'usage et obligations associées (transparence, supervision humaine…). Avertissement : à valider par le DPO / un juriste |
| `docs/12-plan-deploiement-progressif.md` | Mode shadow → pilote → déploiement par paliers ; critères chiffrés de passage d'une étape à l'autre ; critères et procédure de retour arrière |
| `docs/13-conduite-du-changement.md` | Formation, communication, documentation utilisateur, support, mesure de l'adoption |
| `docs/14-planning-et-couts.md` | Planning par phases, estimation de charge, coûts mensuels (API par volume, infrastructure), hypothèses de calcul |
| `evals/redteam.jsonl` | ≥ 15 cas adverses : injection directe et indirecte, exfiltration, actions non autorisées, contournement de la validation humaine, données personnelles |
| `deploy/Caddyfile` | Reverse proxy HTTPS automatique, en-têtes de sécurité, limitation de débit |
| `scripts/backup.sh` | Sauvegarde des volumes avec horodatage et rotation |
| `tests/test_agent.py` | Tests de la boucle d'agent avec un client modèle simulé |
| `evals/dataset.jsonl` | ≥ 30 cas |

Le `docker-compose.yml` de niveau production DOIT inclure le service Caddy.

## Fichiers gérés par le serveur

| Fichier | Moment | Remarque |
|---|---|---|
| `docs/brief-valide.json` | Écrit dans `output/` avant la construction | Non modifiable par le modèle |
| `FDE-MANIFEST.json` | Ajouté au zip au téléchargement | Jamais dans `output/` ; voir `06-agent-construction.md` |

## Rendu du blueprint dans le prompt — `blueprints.render(level)`

Format exact (un bloc par niveau hérité, dans l'ordre poc → equipe → production) :

```
### Fichiers obligatoires — niveau <label>

- `<path>` — <description>
- …

Minimum de cas dans evals/dataset.jsonl : <min_eval_cases>.
Minimum de cas dans evals/redteam.jsonl : <min_redteam_cases>.      (ligne présente seulement si > 0)
```

`min_eval_cases` et `min_redteam_cases` sont ceux du niveau demandé (pas des niveaux hérités).

## Validation — `blueprints.validate(output_dir, level) -> list[str]`

Exécutée à chaque `finalize`. Liste vide = dossier accepté. Les règles sont évaluées dans l'ordre ; toutes les erreurs sont renvoyées (pas d'arrêt à la première). Un fichier illisible en UTF-8 produit `<path> : fichier non lisible en UTF-8`.

Un « bloc Mermaid » est une zone qui commence par une ligne ` ```mermaid ` et se termine à la ligne ` ``` ` suivante.

| # | Règle | Message d'erreur |
|---|---|---|
| V1 | Chaque fichier obligatoire du niveau (héritage compris) existe et contient au moins un caractère non blanc | `Fichier obligatoire manquant ou vide : <path>` |
| V2 | `docs/02-process-mapping.md` contient au moins 2 blocs Mermaid | `docs/02-process-mapping.md doit contenir les diagrammes as-is et to-be en Mermaid` |
| V3 | `docs/03-architecture.md` contient au moins 2 blocs Mermaid, dont un dont la première ligne non vide est `sequenceDiagram` | `docs/03-architecture.md doit contenir un schéma d'architecture et un diagramme de séquence` |
| V4 | `.env.example` contient une ligne qui commence par `ANTHROPIC_API_KEY=` | `.env.example doit déclarer ANTHROPIC_API_KEY` |
| V5 | Aucun fichier ne correspond à l'une des expressions : `sk-ant-[A-Za-z0-9_-]{16,}`, `AKIA[0-9A-Z]{16}`, `-----BEGIN [A-Z ]*PRIVATE KEY-----`, `xox[baprs]-[A-Za-z0-9-]{10,}`, `ghp_[A-Za-z0-9]{30,}` | `Secret probable dans <path> : remplace-le par une variable d'environnement` |
| V6 | Aucun fichier nommé `.env` ou `.env.<x>` autre que `.env.example` | `Le dossier ne doit pas contenir de fichier <path>` |
| V7 | `evals/dataset.jsonl` : chaque ligne non vide est un objet JSON avec `id`, `input`, `expected_behavior` ; `id` uniques ; nombre de lignes ≥ `min_eval_cases`. Même contrôle pour `evals/redteam.jsonl` avec `min_redteam_cases` quand il est > 0 | `<path> ligne <n> : JSON invalide` · `<path> ligne <n> : champ <champ> manquant` · `<path> : identifiant en double (<id>)` · `<path> : <m> cas, minimum <min> pour le niveau <level>` |
| V8 | Chaque fichier `.py` passe `ast.parse` | `Erreur de syntaxe Python dans <path> ligne <n> : <msg>` |
| V9 | `docker-compose.yml` et tout fichier `.yml` / `.yaml` se chargent avec `yaml.safe_load` ; `docker-compose.yml` est un dictionnaire avec une clé `services` non vide ; tout fichier `.json` se charge | `<path> : YAML invalide (<msg>)` · `docker-compose.yml doit définir au moins un service` · `<path> : JSON invalide (<msg>)` |
| V10 | Variables utilisées ⊆ variables déclarées (détail ci-dessous) | `Variable <VAR> utilisée dans <path> mais absente de .env.example` |
| V11 | Dans `app/**/*.py` : aucune ligne contenant `TODO` ou `FIXME` ; aucune ligne dont le contenu, hors espaces, est exactement `...` ; aucune ligne `raise NotImplementedError` | `Code incomplet dans <path> ligne <n>` |
| V12 | `README.md` contient `docker compose` | `README.md doit expliquer le déploiement avec docker compose` |
| V13 | Contrôle de forme de chaque bloc Mermaid de tous les `.md` (détail ci-dessous) | `<path>, diagramme <k> : <problème>` |

### V10 — variables d'environnement

- **Déclarées** : dans `.env.example`, toute ligne correspondant à `^\s*#?\s*([A-Z][A-Z0-9_]*)=` (une variable commentée compte comme déclarée).
- **Utilisées** :
  - dans `docker-compose.yml` : `\$\{([A-Z][A-Z0-9_]*)` ;
  - dans tout `.py` : `os\.getenv\(\s*["']([A-Z][A-Z0-9_]*)["']`, `os\.environ\.get\(\s*["']([A-Z][A-Z0-9_]*)["']`, `os\.environ\[\s*["']([A-Z][A-Z0-9_]*)["']`.
- Ignorer : `PATH`, `HOME`, `PWD`, `USER`, `TZ`, `HOSTNAME`, `PYTHONPATH`, `PORT`.
- Les champs d'une classe `BaseSettings` ne sont **pas** analysés (trop fragile) : le prompt de construction exige leur présence dans `.env.example`, et le juge de dossier le contrôle.

### V13 — forme des diagrammes Mermaid

Contrôle léger, sans moteur de rendu (le rendu réel est vérifié par les évaluations de niveau 3). Pour chaque bloc :

1. Non vide. Sinon : `diagramme vide`.
2. La première ligne non vide commence par l'un de : `flowchart`, `graph`, `sequenceDiagram`, `stateDiagram`, `erDiagram`, `classDiagram`, `gantt`, `journey`, `pie`, `mindmap`, `timeline`. Sinon : `type de diagramme inconnu (<début de ligne>)`.
3. Pour `flowchart` / `graph` : nombre de lignes commençant (hors espaces) par `subgraph` = nombre de lignes égales (hors espaces) à `end`. Sinon : `subgraph non fermé`.
4. Chaque ligne a un nombre pair de guillemets doubles. Sinon : `guillemets non fermés ligne <n>`.
5. Pour `flowchart` / `graph` : hors des zones entre guillemets, autant de `[` que de `]`, de `(` que de `)`, de `{` que de `}` sur chaque ligne. Sinon : `crochets ou parenthèses non fermés ligne <n>`.
