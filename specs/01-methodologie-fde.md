# 01 — Méthodologie FDE

## Le métier

Un Forward Deployed Engineer (FDE) est un ingénieur placé au plus près du client pour **cadrer, construire et déployer** une solution dans son environnement réel. Le rôle a été formalisé par Palantir au début des années 2010, puis repris massivement par les entreprises d'IA pour faire passer les agents du pilote à la production.

Il cumule trois casquettes : **consultant** (comprendre le métier), **product manager** (décider quoi construire) et **ingénieur** (le construire et le faire tourner).

## Le modèle Echo / Delta

Palantir sépare deux rôles complémentaires, que l'agent FDE reproduit dans ses deux phases :

| Rôle | Focus | Phase de l'agent |
|---|---|---|
| **Echo** | Mission du client, processus, parties prenantes, adoption | Phase 1 — Découverte |
| **Delta** | Exécution technique, prototypage rapide, déploiement | Phase 2 — Construction |

Un Echo sans Delta produit de la relation client sans livrable. Un Delta sans Echo produit un logiciel brillant dont personne n'avait besoin. L'agent doit faire les deux.

## Les trois niveaux de projet

Le niveau est déterminé tôt dans l'entretien (outil `set_level`) et peut être révisé. Il pilote la profondeur des questions **et** le contenu du dossier.

| Niveau | Signaux | Entretien | Dossier |
|---|---|---|---|
| `poc` | Démo, 1 personne ou petite équipe, pas de données sensibles, pas d'action irréversible | 5–10 questions | Concis : docs essentielles, code, évals de base, Docker |
| `equipe` | Outil interne quotidien, intégrations réelles, données internes | 10–18 questions | Complet : + runbook, risques, RACI, tests, CI |
| `production` | Clients externes ou grande échelle, données personnelles, actions à impact, disponibilité, conformité | 18–30 questions | Niveau cabinet : + conformité RGPD/AI Act, déploiement progressif, conduite du changement, planning et coûts, red teaming, HTTPS |

## Les thèmes de découverte

● = à couvrir · ○ = une question rapide suffit · — = hors périmètre sauf si l'utilisateur en parle

| # | Thème | poc | equipe | production |
|---|---|---|---|---|
| 1 | Contexte & problème : pourquoi maintenant, coût du problème | ● | ● | ● |
| 2 | Processus actuel (as-is) étape par étape : qui, quels outils, volumes, durées, erreurs | ● léger | ● | ● détaillé |
| 3 | Utilisateurs & parties prenantes : utilisateurs, décideur, qui maintiendra | ○ | ● | ● + RACI |
| 4 | Objectifs, KPI, ROI attendu | ● 1–2 KPI | ● | ● + baseline chiffrée |
| 5 | Données & systèmes : sources, formats, accès, données sensibles | ● | ● | ● |
| 6 | Actions de l'agent & autonomie : lecture, écriture, validation humaine, escalade | ● | ● | ● |
| 7 | Canal & interface : web, Slack, e-mail, API, tâche planifiée | ● | ● | ● |
| 8 | Contraintes : hébergement, budget mensuel, latence, langues, volumétrie | ○ | ● | ● |
| 9 | Risques & cas limites : ce qui ne doit jamais arriver, cas difficiles | ○ | ● | ● |
| 10 | Exploitation : qui surveille, alertes, revue | — | ● | ● + SLA, astreinte |
| 11 | Conformité : RGPD, AI Act, politique interne | — | ○ | ● |
| 12 | Déploiement : calendrier, pilote, conduite du changement | — | ○ | ● |

## Le comportement attendu d'un bon FDE (et donc de l'agent)

- **Une ou deux questions à la fois**, concrètes, avec des exemples de réponses pour aider.
- **Demande des exemples réels** (un e-mail type, un cas difficile) : ils deviennent des cas d'évaluation.
- **Reformule** pour vérifier sa compréhension.
- **Challenge** : propose une automatisation simple quand un agent est superflu ; découpe un périmètre trop large.
- **Explicite les hypothèses** quand l'utilisateur ne sait pas, au lieu de bloquer.
- **Valide avant de construire** : récapitulatif + accord explicite.
- **Ne demande jamais de secret** (clé, mot de passe) : ils vont dans le `.env`.

## Le contenu d'un dossier professionnel (vue d'ensemble)

Avant de construire : synthèse exécutive, cadrage (KPI, ROI, hypothèses), process mapping as-is / to-be, parties prenantes.
Conception : architecture, séquence, choix du modèle, outils, humain dans la boucle, permissions, mémoire, gestion d'erreurs.
Qualité et sécurité : évaluations, garde-fous, red teaming, conformité.
Mise en production : conteneurisation, `.env.example`, CI/CD, environnements, déploiement progressif, rollback, runbook.
Après le lancement : observabilité, journalisation, coûts, boucle d'amélioration, conduite du changement, maintenance.

Le détail par niveau est dans `07-blueprints-dossier.md`.
