# Pack de spécifications — Agent FDE (Forward Deployed Engineer) · v2

Ce pack décrit **entièrement** l'application à construire. Il est fait pour être donné à un modèle de code dans une boucle d'agent : chaque étape du plan a ses lectures, ses fichiers à produire, ses tests et ses commandes de vérification.

## Le produit en une phrase

Une application web auto-hébergée sur un VPS qui, via l'API Anthropic, **mène un entretien de découverte** comme un Forward Deployed Engineer senior, puis **génère un dossier de projet complet et prêt à déployer** (documentation, schémas, code, `.env.example`, Docker, évaluations, garde-fous, observabilité) pour l'agent IA dont l'utilisateur a besoin. La profondeur s'adapte au niveau du projet : **POC**, **Équipe** ou **Production**.

## Contenu

| Fichier | Contenu |
|---|---|
| `AGENTS.md` | Consignes du modèle de code : boucle de travail, règles, pièges. **À lire en premier** |
| `GLOSSAIRE.md` | Vocabulaire du projet |
| `00-vision.md` | Problème, utilisateurs, périmètre, principes |
| `01-methodologie-fde.md` | Le métier de FDE, niveaux, thèmes de découverte |
| `02-architecture.md` | Composants, machine à états, séquences, modèle de données, arborescence du dépôt |
| `03-specs-fonctionnelles.md` | Parcours, écrans, user stories US-01 à US-12, textes de l'interface |
| `04-specs-api.md` | Routes, vue de session, flux SSE |
| `05-agent-decouverte.md` | Phase 1 : algorithme du tour, validation du brief, réouverture |
| `06-agent-construction.md` | Phase 2 : boucle, outils, chemins sûrs, compaction, manifeste |
| `07-blueprints-dossier.md` | Fichiers du dossier généré par niveau ; validateur V1 à V13 |
| `08-securite-garde-fous.md` | Menaces M1 à M11, en-têtes, conteneur, données personnelles |
| `09-observabilite-journalisation.md` | Logs, coûts, sauvegarde, disponibilité |
| `10-evaluations.md` | Tests, évaluations d'entretien et de dossier, seuils |
| `11-deploiement-vps.md` | Variables, démarrage, Docker, exploitation, CI |
| `12-plan-de-realisation.md` | **Les 14 étapes**, détaillées |
| `13-definition-of-done.md` | Checklist de livraison |
| `14-charte-ui.md` | Charte visuelle, structure du front, comportements, états |
| `15-tests-et-faux-client.md` | Outillage de test, faux client, mode démo, scénarios E1 à E10 |
| `prompts/` | Prompts système : découverte, construction, simulateur d'utilisateur, juges |
| `schemas/` | Schémas JSON : brief, outils, événements SSE, session, blueprints |
| `examples/` | Trois briefs de référence (un par niveau) ; extraits d'un dossier réussi |
| `evals/` | Personas simulés |
| `reference/` | `.env.example`, `docker-compose.yml`, `Caddyfile`, `Dockerfile`, maquette `frontend/mockup.html` |

## Utilisation dans une boucle d'agent

1. Dépôt vide ; dézipper le pack dans `specs/`.
2. Donner `specs/AGENTS.md` comme instructions au modèle de code.
3. Chaque itération traite **une étape** de `12-plan-de-realisation.md` et se termine par un commit. `PROGRESS.md` sert de mémoire entre les itérations.
4. Étapes 0 à 9 : aucune clé nécessaire. Étapes 10 à 12 : `ANTHROPIC_API_KEY` dans l'environnement de la boucle ; plafonds de tokens indiqués dans chaque étape.
5. Fin : `13-definition-of-done.md`.

## Prérequis de l'environnement de la boucle

Python 3.11 ou plus, `git`, Docker avec Compose v2, accès réseau à PyPI, à `cdn.jsdelivr.net` (une fois, étape 8), à Docker Hub et à l'API Anthropic (étapes 10 à 12).

## Conventions

- **DOIT / NE DOIT PAS** : obligatoire. **DEVRAIT** : recommandé. **PEUT** : optionnel.
- Les identifiants techniques sont à reprendre à l'identique.
- Les noms de modèles Anthropic sont des valeurs par défaut, modifiables par variables d'environnement.

## Changements par rapport à la v1 du pack

Ajouts : glossaire, briefs et extraits d'exemple, charte UI et maquette, spécification du faux client et du mode démo, reprise de l'entretien, budget de tokens et file d'attente des constructions, vérification des modèles au démarrage, purge et sauvegarde, manifeste du zip, versions des prompts, contrôle des diagrammes (V13), CI de l'application, plan réécrit en 14 étapes détaillées. Corrections : `chat_log` remplace l'ancien `chat_extra`, bibliothèques du front servies localement, règle V10 précisée.
