# Journal des versions

## Non publié

### Ajouté

- Indicateur de progression de la construction : champ `progress` dans la vue de session, bandeau animé (temps écoulé, étape N / max, fichiers écrits, barre estimée), état final « Dossier prêt » / « Erreur » avec reprise, alerte après 5 min sans activité ou connexion perdue.
- Estimation de progression par niveau : nombre de fichiers attendus moyen (POC 25, Équipe 50, Production 70), jamais inférieur aux fichiers obligatoires du blueprint ; « estimation dépassée » au-delà de 95 %.
- Validateur : règles V14 (compose `equipe`/`production` durci : `cap_drop: [ALL]`, `no-new-privileges`, `read_only: true`), V15 (événements du runbook présents dans le code), V16 (pas de `Bash(cat:*)`, `curl`, `wget`, `node`, `npm`, `npx`, `WebFetch`, `WebSearch` autorisés sans justification).
- Prompt de construction : section « Durcissement du dossier généré ».

### Corrigé

- V16 ne signale plus les outils cités dans une liste d'outils interdits sur plusieurs lignes.

## 1.1.0 — 2026-12-09

### Ajouté

- Questions structurées pendant l'entretien : outil `ask_user` (choix unique, choix multiple, curseur, oui/non, jusqu'à 2 questions par message), événement SSE `ask`, rendu dans l'interface (« Autre… » pour une réponse libre) ; la réponse part comme message utilisateur « question : réponse ».
- Prompt de découverte réglé pour utiliser `ask_user`, faux client de démonstration adapté.

### Connu

- Évaluation d'entretien après réglage : ÉCHEC (D9 78 %, D1 sur P2) ; voir « Réglages des prompts » de `PROGRESS.md`.

## 1.0.0 — 2026-12-08

Première version. Pas encore vérifiée avec Docker ni avec l'API réelle (voir « Blocages » de `PROGRESS.md`) ; tag `v1.0.0` non posé.

### Ajouté

- Entretien de découverte en streaming, avec choix du niveau (POC, Équipe, Production) et brief validé.
- Construction du dossier en tâche de fond, validateur (règles V1 à V13), reprise après erreur et modification du dossier.
- API REST et SSE, accès par mot de passe, téléchargement du dossier en `.zip`.
- Interface web sans étape de build, aperçu Markdown et Mermaid, mode démonstration.
- Fichiers de déploiement Docker et Caddy, script de sauvegarde, intégration continue.
- Évaluations d'entretien et de dossier, revue de sécurité (`docs/securite.md`).
