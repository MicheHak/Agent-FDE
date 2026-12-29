# Agent FDE

> **État : en développement.** Version 1.1.0 plus des évolutions non publiées (voir [CHANGELOG.md](CHANGELOG.md)). Testée en local avec l'API réelle, pas encore déployée sur un VPS avec un nom de domaine.

## Présentation

Agent FDE (Forward Deployed Engineer) est une application web auto-hébergée. Elle mène un entretien de découverte sur l'agent IA dont vous avez besoin, puis génère son dossier de projet complet, à télécharger en `.zip`.

- Trois niveaux de dossier : **POC**, **Équipe**, **Production**.
- Entretien en streaming, récapitulatif validé par vous avant toute construction.
- Questions à choix pendant l'entretien (boutons, cases, curseur, oui/non, « Autre… ») pour écrire le moins possible.
- Construction suivie en direct : bandeau de progression (temps écoulé, étape, fichiers écrits, pourcentage estimé selon le niveau), alerte en cas d'inactivité ou de connexion perdue.
- Atelier latéral : l'arborescence du dossier se remplit pendant la construction, le fichier en cours s'écrit sous vos yeux (Markdown mis en forme, schémas dessinés une fois le fichier fini), et le curseur animé de l'agent suit le texte.
- Dossier contrôlé par un validateur (règles V1 à V25 : structure, sécurité du compose, permissions de l'agent généré, grammaire des diagrammes, exécution de contenu non fiable, sections de conception du système, contrôle de sortie), modifiable ensuite.
- FastAPI (un seul worker Uvicorn), front sans étape de build, Docker et Caddy, modèles Anthropic.

## Captures d'écran

| Accueil | Construction |
|---|---|
| ![Accueil](docs/captures/accueil.png) | ![Construction](docs/captures/construction.png) |

| Atelier pendant la construction | Atelier, dossier prêt |
|---|---|
| ![Atelier en direct](docs/captures/atelier-direct.png) | ![Atelier, dossier prêt](docs/captures/atelier.png) |

| Dossier prêt | Aperçu d'un fichier |
|---|---|
| ![Dossier prêt](docs/captures/pret.png) | ![Aperçu](docs/captures/apercu.png) |

Captures prises en mode démonstration (réponses simulées).

## Installation

Prérequis : un VPS Linux (Debian 12 ou Ubuntu 24.04 ; 2 vCPU, 2 Go de RAM, 20 Go de disque), un nom de domaine pointant vers son adresse IP, une clé API Anthropic.

```bash
# 1. Sur le VPS : installer Docker (avec le plugin Compose v2)
curl -fsSL https://get.docker.com | sh

# 2. Récupérer le projet
git clone https://github.com/MicheHak/agent-fde.git fde-agent && cd fde-agent

# 3. Configurer : ANTHROPIC_API_KEY, ACCESS_PASSWORD, DOMAIN
cp .env.example .env && nano .env

# 4. Lancer
docker compose up -d --build

# 5. Vérifier
docker compose ps && curl -s https://<domaine>/api/health
```

Pare-feu recommandé : `ufw allow 22,80,443/tcp && ufw allow 443/udp && ufw enable`.

## Configuration

Les variables se règlent dans `.env`. Après un changement : `docker compose up -d`. Un entier invalide retombe sur sa valeur par défaut, avec un avertissement dans les logs.

| Variable | Défaut | Rôle |
|---|---|---|
| `ANTHROPIC_API_KEY` | aucune | Clé API Anthropic (obligatoire hors mode démo) |
| `ACCESS_PASSWORD` | vide | Mot de passe de l'interface ; vide = accès libre |
| `DOMAIN` | aucune | Lu par Caddy ; `:80` pour un essai sans HTTPS |
| `MODEL_DISCOVERY` | `claude-sonnet-5-5` | Modèle de l'entretien |
| `MODEL_BUILD` | `claude-sonnet-5-6` | Modèle qui écrit et corrige le dossier |
| `MODEL_REVIEW` | `claude-opus-5-6` | Modèle de la relecture critique (conservation des données 30 jours exigée par Anthropic) |
| `DISCOVERY_MAX_TOKENS` | `8000` | Sortie maximale par appel en entretien |
| `BUILD_MAX_TOKENS` | `16000` | Sortie maximale par appel en construction |
| `MAX_BUILD_TURNS` | `90` | Tours maximum d'une construction |
| `MAX_BUILD_TOKENS_TOTAL` | `2000000` | Budget de tokens non mis en cache par construction |
| `ADVERSARIAL_REVIEW` | `on` | Revue adverse avant livraison (tous les niveaux, modifications comprises) : un second appel du modèle compare le dossier au brief et le relit comme un attaquant, comme un utilisateur et du côté métier (cas oubliés, réponses fausses, pannes) ; `off` la désactive. Coût : un appel (dossier entier en entrée) par tour de revue, compté dans `MAX_BUILD_TOKENS_TOTAL`. Une réponse inexploitable est relancée une fois ; si la revue n'aboutit pas ou si le budget est épuisé (y compris par la revue elle-même, constats bloquants non corrigés), le dossier est livré et le rapport le dit. Si les corrections demandées épuisent le budget ou le nombre de tours, le dossier est livré tel quel s'il passe encore le validateur, sinon la construction s'arrête en erreur (« Reprendre ») |
| `REVIEW_MAX_ROUNDS` | `2` | Nombre maximal de corrections demandées par la revue, limité à 1 en POC pour contenir le coût ; s'il reste des points bloquants, le dossier est livré et le journal de construction le dit ; le rapport est joint au dossier (`docs/revue-adverse.md`) |
| `MAX_CONCURRENT_BUILDS` | `2` | Constructions simultanées |
| `MAX_FILES` | `150` | Fichiers maximum par dossier |
| `MAX_FILE_BYTES` | `250000` | Taille maximale d'un fichier généré |
| `COMPACT_CHARS` | `350000` | Seuil de compaction de l'historique |
| `RETENTION_DAYS` | `0` | Purge des projets inactifs (0 = jamais) |
| `LOG_LEVEL` | `INFO` | Niveau de log |
| `PRICE_INPUT_PER_MTOK` | vide | Tarif d'entrée, en dollars par million de tokens (un seul tarif pour les trois modèles : le coût affiché est approximatif) |
| `PRICE_OUTPUT_PER_MTOK` | vide | Tarif de sortie |
| `PRICE_CACHE_READ_PER_MTOK` | vide | Tarif de lecture du cache |
| `PRICE_CACHE_WRITE_PER_MTOK` | vide | Tarif d'écriture du cache |
| `DATA_DIR` | `/data` | Dossier des projets (fixé par l'image ; `./.data` en développement) |
| `FRONTEND_DIR` | `/srv/frontend` | Dossier du front (fixé par l'image ; `./frontend` en développement) |
| `FDE_FAKE_LLM` | vide | `1` = mode démo, ignoré si `ACCESS_PASSWORD` est défini |

Le coût estimé ne s'affiche que si les quatre tarifs sont renseignés.

## Utilisation

1. Ouvrir `https://<domaine>` et saisir le mot de passe.
2. Cliquer sur « + Nouveau projet » et décrire le besoin. « Entrée » envoie, « Maj + Entrée » saute une ligne.
3. Répondre aux questions. Quand les réponses sont prévisibles (niveau, fréquence, volume, oui/non…), le FDE propose des questions à choix sous son message : boutons (choix unique), cases à cocher (choix multiple), curseur avec valeur et unité, ou oui/non, avec toujours « Autre… » pour répondre librement. Le niveau retenu s'affiche avec sa justification.

   ![Questions à choix](docs/captures/questions.png)
4. Relire le récapitulatif, le corriger si besoin, puis le valider : la construction démarre. Un bandeau sous la conversation montre l'avancement. Le pourcentage est une estimation fondée sur le nombre moyen de fichiers par niveau (POC 25, Équipe 50, Production 70) ; au-delà de 95 %, il affiche « estimation dépassée » jusqu'à la fin. Fermer l'onglet n'interrompt pas la construction.

   L'atelier s'ouvre à côté de la conversation dès que l'agent écrit son premier fichier. « Suivi de l'agent » affiche toujours le fichier en cours ; cliquer sur un autre fichier suspend le suivi, « Suivre l'agent » le reprend. Le bouton « Atelier » de l'en-tête, ou « Échap », ouvre et ferme le panneau.
5. Consulter les fichiers (aperçu au clic, ou « Explorer le dossier » pour les parcourir dans l'atelier), puis « Télécharger le dossier (.zip) ».

Une fois le dossier prêt, un message relance la construction pour une modification ponctuelle. Si le besoin a changé, utiliser « Reprendre l'entretien ». Après une erreur, « Reprendre la construction » repart du dernier état sauvegardé.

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

La restauration **remplace** toutes les données actuelles par celles de l'archive. `scripts/backup.sh` garde les 14 dernières archives dans `backups/`.

**Surveillance** : brancher un moniteur HTTP externe (UptimeRobot, Uptime Kuma…) sur `https://<domaine>/api/health`, toutes les 5 minutes.

## Sécurité

- Définir un `ACCESS_PASSWORD` long et unique : sans lui, n'importe qui consomme vos crédits API et lit vos projets.
- Fixer un plafond de dépenses mensuel dans la console Anthropic.
- Sur le VPS : n'ouvrir que les ports 22, 80 et 443, se connecter en SSH par clé uniquement, activer `unattended-upgrades`.
- `DOMAIN=:80` sert en HTTP sans chiffrement : réservé aux essais locaux.
- Revue des menaces et preuves : [docs/securite.md](docs/securite.md).

## Données

- **Envoi à un tiers** : le contenu des entretiens et des dossiers est envoyé à l'API Anthropic. Voir les [conditions commerciales](https://www.anthropic.com/legal/commercial-terms) et la [politique de confidentialité](https://www.anthropic.com/legal/privacy) du fournisseur.
- Évitez de coller des données personnelles réelles : anonymisez vos exemples.
- **Conservation** : illimitée par défaut. `RETENTION_DAYS` active une purge quotidienne des projets inactifs.
- **Effacement** : supprimer un projet efface son entretien et ses fichiers. Les sauvegardes expirent par rotation.
- **Sauvegardes** : les archives contiennent les entretiens ; appliquer la même durée de conservation et les stocker chiffrées.
- **Logs** : ni le contenu des messages ni celui des fichiers, seulement des tailles et des identifiants.

## Coûts constatés

Mesures du 2026-12-08 avec l'API réelle, une construction par niveau (rapports [POC et Équipe](docs/evals/dossier-2026-12-08.md), [Production](docs/evals/dossier-production-2026-12-08.md)). Le prompt de construction a été ajusté entre les deux : POC et Équipe n'ont pas été remesurés depuis.

| Niveau | Tokens | Durée de construction | Rejets de `finalize` |
|---|---|---|---|
| POC | 1 023 433 | 2 039 s (environ 34 min) | 0 |
| Équipe | 2 978 848 | 2 119 s (environ 35 min) | 0 |
| Production | 2 910 922 | 2 052 s (environ 34 min) | 0 |

Entretien : le coût d'un entretien seul n'a pas été isolé. L'évaluation de six entretiens, utilisateur simulé et juge compris, a consommé 1 023 913 tokens ([rapport](docs/evals/entretien-2026-12-08.md)).

Le coût d'une construction est borné par `MAX_BUILD_TOKENS_TOTAL` et `MAX_BUILD_TURNS`. Le compteur de tokens de chaque projet s'affiche dans l'en-tête.

## Limites connues

- Un seul worker Uvicorn : verrous, file d'attente et tâches de fond sont en mémoire.
- Pas de multi-utilisateur : un mot de passe unique, des projets partagés.
- Pas d'import de documents : tout passe par la conversation.
- L'estimation de coût est simplifiée : un seul jeu de tarifs, appliqué à tous les modèles.
- Non vérifié à ce jour : le déploiement sur un VPS avec un nom de domaine (HTTPS) (voir [PROGRESS.md](PROGRESS.md)).
- Tours sans texte autour des questions à choix (dernière évaluation d'entretien en échec sur l'expérience) : corrigés par un garde-fou dans le code et une règle du prompt de découverte, pas encore remesurés sur un vrai entretien.
- Règles V14 à V25 du validateur (V17 mesurée une fois en `poc`), sections de conception du système et estimation de progression : couvertes par les tests, pas encore mesurées sur une construction réelle.

## Développement

Python 3.12. Préparer l'environnement : `python3 -m venv .venv && make install`.

| Commande | Effet |
|---|---|
| `make demo` | Application sur `http://localhost:8000` avec réponses simulées, sans clé API |
| `make dev` | Application avec la vraie API (`ANTHROPIC_API_KEY` dans l'environnement) |
| `make lint` | Contrôle `ruff` |
| `make test` | Tests et couverture (80 % minimum), sans appel à l'API |
| `make test-e2e` | Tests navigateur (au préalable : `playwright install --with-deps chromium`) |
| `make eval-interview` | Évaluations d'entretien |
| `make eval-dossiers` | Évaluations de dossier (demande Docker) |

Les deux commandes `eval-` appellent l'API réelle et sont **facturées** ; `--max-tokens-total` en fixe le plafond.

Les spécifications sont dans `specs/`, le suivi de réalisation dans [PROGRESS.md](PROGRESS.md).
