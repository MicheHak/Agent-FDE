# 00 — Vision produit

## Problème

Concevoir un agent IA utile demande un travail qu'on saute presque toujours : comprendre le processus réel, savoir qui décide, définir ce que l'agent a le droit de faire, mesurer le succès, prévoir les garde-fous et l'exploitation. Résultat : des prototypes qui ne passent jamais en production, ou des agents qui ne correspondent pas au besoin.

Dans les entreprises qui déploient de l'IA, ce travail est fait par des **Forward Deployed Engineers (FDE)** : des ingénieurs placés au contact du client, à la fois consultant, product manager et développeur.

## Solution

**Agent FDE** : une application web qui joue ce rôle.

1. **Entretien de découverte** — l'agent pose les bonnes questions, une ou deux à la fois, challenge le besoin, évalue le niveau du projet (POC / Équipe / Production) et adapte la profondeur de l'entretien.
2. **Validation** — il présente un récapitulatif structuré (le *brief*) et attend l'accord explicite.
3. **Construction** — il génère un dossier de projet complet : documentation de niveau cabinet de conseil, process mapping, architecture, code de l'agent, prompts, évaluations, garde-fous, observabilité, journalisation, conteneurisation, `.env.example`.
4. **Livraison** — l'utilisateur télécharge un `.zip`. Il n'a plus qu'à remplir le `.env` et lancer `docker compose up -d`.
5. **Itération** — l'utilisateur peut demander une modification ponctuelle du dossier, ou reprendre l'entretien si le besoin a changé ; le brief et le dossier sont alors mis à jour ensemble.

## Utilisateurs

| Persona | Besoin | Niveau typique |
|---|---|---|
| Indépendant / consultant IA | Produire vite des dossiers professionnels pour ses clients | Tous |
| Responsable d'équipe métier | Obtenir un agent interne sans équipe tech dédiée | POC, Équipe |
| Équipe tech / DSI | Cadrer proprement un agent avant de l'industrialiser | Équipe, Production |

## Périmètre (v1)

- Une instance mono-utilisateur ou petite équipe, protégée par mot de passe, sur un VPS.
- Plusieurs projets (sessions) en parallèle, reprenables.
- Entretien en streaming, construction en tâche de fond avec suivi en direct.
- Aperçu des fichiers générés dans le navigateur, y compris le rendu des diagrammes Mermaid.
- Téléchargement du dossier en `.zip`.
- Demandes de modification après livraison ; reprise de l'entretien.
- Maîtrise des coûts : budget de tokens par construction, constructions simultanées limitées, tokens et coût estimé affichés.
- Conservation des données paramétrable (purge automatique), sauvegarde planifiable.
- Manifeste de traçabilité dans chaque zip (modèles, versions des prompts, tokens).
- Mode démonstration sans clé API pour le développement et les tests.

## Hors périmètre (v1)

- Déploiement automatique du dossier généré sur une infrastructure.
- Multi-tenant avec comptes utilisateurs, facturation.
- Exécution du code généré à chaque construction (en v1, cette vérification est faite par les évaluations de dossier, pas à chaque dossier).
- Import de documents pendant l'entretien (v1.1).
- Endpoint de métriques Prometheus pour l'application elle-même.
- Entretien vocal.

## Principes de conception

1. **Le FDE challenge.** Il dit quand un agent n'est pas la bonne solution, quand le périmètre est trop large, et il découpe.
2. **Rien n'est inventé.** Tout ce qui ne vient pas de l'utilisateur est marqué « Hypothèse ».
3. **Proportionnalité.** Un POC n'a pas besoin d'une AIPD ni d'un plan de déploiement progressif ; une mise en production, si.
4. **Prêt à déployer.** Le livrable n'est pas une maquette : code exécutable, configuration cohérente, aucun secret en dur.
5. **Traçable.** Chaque décision du dossier renvoie au brief validé, qui est inclus dans le zip.

## Indicateurs de succès du produit

| KPI | Cible v1 |
|---|---|
| Dossiers générés qui passent la validation automatique du premier coup | ≥ 80 % |
| Dossiers dont `docker compose up` démarre sans modification hors `.env` | 3 sur 3 dans les évaluations de dossier (X3) |
| Score moyen du juge sur la qualité de l'entretien (grille `10-evaluations.md`) | ≥ 4 / 5 |
| Durée d'entretien médiane | POC < 10 min, Équipe < 20 min, Production < 40 min |

## Évolutions envisagées (v2+)

- Bac à sable qui construit l'image Docker générée et lance les tests + évals.
- Export du dossier vers un dépôt Git (GitHub/GitLab).
- Import de documents (process existants, exemples) pendant l'entretien.
- Bibliothèque de modèles de dossiers par secteur.
