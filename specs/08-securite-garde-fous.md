# 08 — Sécurité et garde-fous

Deux sujets distincts :
1. la sécurité de **l'application FDE** elle-même ;
2. les garde-fous que l'application **impose aux agents qu'elle génère** (déjà décrits dans `prompts/build-system.md` et vérifiés en partie par le validateur).

## Menaces sur l'application FDE

| # | Menace | Impact | Mesure obligatoire |
|---|---|---|---|
| M1 | Accès non autorisé à l'instance publique | Consommation de crédits API, lecture des projets | `ACCESS_PASSWORD` + comparaison en temps constant (`hmac.compare_digest`) ; limitation à 5 tentatives de connexion par minute et par IP ; avertissement au démarrage si vide |
| M2 | Traversée de chemin via les outils ou `GET /files` | Lecture / écriture hors du dossier de sortie | Règles de chemin de `06-agent-construction.md` ; vérification `resolve()` + `is_relative_to(output)` |
| M3 | Secrets dans le dossier généré | Fuite de clés dans un zip partagé | Règle V5 / V6 du validateur ; interdiction d'écrire `.env` ; le prompt de découverte ne demande jamais de secret |
| M4 | Injection de prompt par l'utilisateur pour détourner l'agent (ex. lui faire écrire hors périmètre) | Faible : l'utilisateur est l'administrateur | Les outils ne peuvent agir que sur `output/` ; aucun outil réseau ni shell |
| M5 | XSS via le Markdown rendu (chat, aperçus) | Vol du jeton dans `localStorage` | `DOMPurify.sanitize` sur tout HTML issu de Markdown ; Mermaid en `securityLevel: "strict"` ; CSP `script-src 'self'` (bibliothèques servies localement) ; test E8 |
| M6 | Épuisement de budget (boucle infinie, constructions multiples) | Coût API | `MAX_BUILD_TURNS`, `MAX_BUILD_TOKENS_TOTAL`, `MAX_CONCURRENT_BUILDS`, `BUILD_MAX_TOKENS`, au plus 6 appels modèle par tour de découverte ; compteur de tokens et coût visibles ; plafond de dépenses dans la console Anthropic |
| M7 | Déni de service par gros messages | Mémoire, coût | Messages limités à 20 000 caractères ; `MAX_FILES`, `MAX_FILE_BYTES` |
| M8 | Fuite de la clé Anthropic | Usage frauduleux | Clé uniquement en variable d'environnement ; jamais renvoyée par l'API ni écrite dans les logs ; `.env` hors de l'image (`.dockerignore`) |
| M9 | Interception réseau | Vol du mot de passe | HTTPS obligatoire via Caddy ; HSTS |
| M10 | Mode démo activé en production | Faux dossiers livrés | `FDE_FAKE_LLM` ignoré dès que `ACCESS_PASSWORD` est défini ; bandeau visible en mode démo |
| M11 | Conservation illimitée d'entretiens contenant des données de clients | Non-conformité RGPD | `RETENTION_DAYS`, suppression manuelle, section « Données » du README |

## En-têtes HTTP (posés par Caddy)

```
Strict-Transport-Security: max-age=31536000; includeSubDomains
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: no-referrer
Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'
```

Mermaid injecte des styles en ligne, d'où `'unsafe-inline'` pour les styles uniquement.

## Conteneur

- Image `python:3.12-slim`, utilisateur non-root (UID 1000), pas de paquets inutiles.
- Système de fichiers en lecture seule (`read_only: true`) sauf le volume `/data` et un `tmpfs` sur `/tmp`.
- `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`.
- Le port 8000 de l'application n'est **pas** publié sur l'hôte : seul Caddy (80/443) l'est.

## VPS (recommandations dans le README)

- Pare-feu : seuls 22, 80, 443 ouverts (`ufw`).
- Connexion SSH par clé uniquement, mises à jour de sécurité automatiques (`unattended-upgrades`).
- Plafond de dépenses configuré dans la console Anthropic.

## Garde-fous imposés aux agents générés (rappel)

| Garde-fou | Où c'est exigé | Vérifié par |
|---|---|---|
| Validation et taille max des entrées | `prompts/build-system.md` | Tests générés (equipe+) |
| Contenus externes traités comme données | idem | `evals/redteam.jsonl` (production) |
| Liste blanche des outils | idem | Tests générés |
| `pending_approval` pour les actions à validation humaine | idem + brief (`validation_humaine`) | Validation du brief (action irréversible ⇒ validation) |
| Masquage des données personnelles dans les logs | idem | Tests générés |
| Limites de tours et de tokens | idem | Revue / évals |
| Aucun secret en dur | idem | Validateur V5, V6 |
| Diagrammes bien formés | idem | Validateur V13 ; rendu réel dans les évaluations de niveau 3 |

## Données personnelles traitées par l'application FDE

Les entretiens peuvent contenir des informations sur l'organisation de l'utilisateur et, parfois, des données personnelles (noms, exemples de messages de clients).

| Sujet | Règle |
|---|---|
| Sous-traitant | Le contenu des entretiens et des dossiers est envoyé à l'API Anthropic. Le README DOIT le dire dans une section « Données » et renvoyer vers les conditions du fournisseur |
| Minimisation | Le prompt de découverte ne demande jamais de secret ; l'interface affiche sous la zone de saisie du premier message : « Évitez de coller des données personnelles réelles : anonymisez vos exemples. » |
| Conservation | `RETENTION_DAYS` (0 = illimitée) ; purge quotidienne ; suppression manuelle par projet |
| Logs | Jamais le contenu des messages ni des fichiers (seulement des tailles et des identifiants) |
| Sauvegardes | Les archives de `scripts/backup.sh` contiennent les entretiens : même durée de conservation, stockage chiffré recommandé |
| Effacement | Supprimer un projet efface `session.json` et `output/` ; les sauvegardes expirent par rotation |
