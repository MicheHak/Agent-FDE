# Journal des versions

## 1.0.0 — 2026-12-08

Première version. Pas encore vérifiée avec Docker ni avec l'API réelle (voir « Blocages » de `PROGRESS.md`) ; tag `v1.0.0` non posé.

### Ajouté

- Entretien de découverte en streaming, avec choix du niveau (POC, Équipe, Production) et brief validé.
- Construction du dossier en tâche de fond, validateur (règles V1 à V13), reprise après erreur et modification du dossier.
- API REST et SSE, accès par mot de passe, téléchargement du dossier en `.zip`.
- Interface web sans étape de build, aperçu Markdown et Mermaid, mode démonstration.
- Fichiers de déploiement Docker et Caddy, script de sauvegarde, intégration continue.
- Évaluations d'entretien et de dossier, revue de sécurité (`docs/securite.md`).
