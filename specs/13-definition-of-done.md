# 13 — Definition of Done (checklist de livraison v1)

Chaque ligne est cochée avec sa preuve (nom de test, commande, rapport) dans `PROGRESS.md`. Une ligne non atteinte est laissée décochée avec l'écart expliqué : ne jamais cocher sans preuve.

## Fonctionnel
- [ ] US-01 à US-12 de `03-specs-fonctionnelles.md` : chaque critère d'acceptation couvert par un test ou une vérification notée
- [ ] Scénarios E1 à E10 (`15-tests-et-faux-client.md`) réussis
- [ ] Les trois niveaux produisent un dossier accepté par le validateur avec la vraie API (étape 12)
- [ ] Un dossier généré de chaque niveau se construit et démarre avec `docker compose` (X3)
- [ ] Modification après livraison et reprise de l'entretien testées

## Agent
- [ ] Prompts lus depuis `backend/app/prompts/`, schémas et blueprints depuis `backend/app/resources/` ; rien de codé en dur
- [ ] Validation du brief B1 à B4 ; validateur V1 à V13
- [ ] Compaction, troncature, reprise, modification, réouverture, budget de tokens, file d'attente : testés
- [ ] Cache de prompt actif (`cache_read_input_tokens > 0` constaté à l'étape 10)
- [ ] Versions des prompts dans le manifeste du zip

## Qualité
- [ ] `make lint`, `make test` (couverture ≥ 80 %) et `make test-e2e` passent
- [ ] Aucun test n'appelle l'API réelle
- [ ] Évals d'entretien au seuil, rapport archivé (ou blocage documenté)
- [ ] Évals de dossier au seuil, rapport archivé (ou blocage documenté)
- [ ] Interface conforme à la maquette (captures dans `docs/captures/`)

## Sécurité
- [ ] `docs/securite.md` : menaces M1 à M11 avec preuve
- [ ] Mode démo impossible avec un mot de passe défini (test)
- [ ] Aucun secret dans le dépôt, l'image ni les logs
- [ ] En-têtes de sécurité présents ; `script-src 'self'`
- [ ] Conteneur : UID 1000, lecture seule, `cap_drop: ALL`, port 8000 non publié

## Exploitation
- [ ] Logs JSON avec les événements de `09-observabilite-journalisation.md`
- [ ] Sauvegarde et restauration testées ; purge testée
- [ ] Redémarrage pendant une construction → reprise fonctionnelle
- [ ] Tokens et coût estimé visibles dans l'interface
- [ ] CI GitHub Actions présente (lint, tests, build)

## Documentation
- [ ] README complet (sections listées à l'étape 13)
- [ ] `PROGRESS.md` à jour : décisions, écarts, réglages des prompts, consommation de tokens
- [ ] `CHANGELOG.md` en 1.0.0 ; tag `v1.0.0`
