# 04 — Spécifications de l'API

Base : `/api`. Format JSON UTF-8. Authentification : en-tête `X-Access-Token: <ACCESS_PASSWORD>` sur toutes les routes sauf `GET /api/health`, `GET /api/config` et `POST /api/login`. Si `ACCESS_PASSWORD` est vide, aucune vérification.

## Format d'erreur

```json
{ "detail": "Message lisible en français" }
```

| Code | Cas |
|---|---|
| 400 | Entrée invalide (message vide ou > 20 000 caractères, chemin refusé) |
| 401 | Jeton absent ou faux |
| 404 | Session ou fichier introuvable |
| 409 | Action incompatible avec la phase, ou tour déjà en cours sur la session |
| 429 | Trop de tentatives de connexion |
| 500 | Erreur interne (détail générique « Erreur interne », trace dans les logs uniquement) |

## Tableau récapitulatif

| Méthode | Route | Phases acceptées | Réponse |
|---|---|---|---|
| GET | `/api/health` | — | 200 JSON |
| GET | `/api/config` | — | 200 JSON |
| POST | `/api/login` | — | 200 / 401 / 429 |
| GET | `/api/sessions` | — | 200 liste |
| POST | `/api/sessions` | — | 201 vue |
| GET | `/api/sessions/{id}` | toutes | 200 vue |
| DELETE | `/api/sessions/{id}` | toutes | 204 |
| POST | `/api/sessions/{id}/messages` | `discovery` → SSE ; `done` → 202 vue | sinon 409 |
| POST | `/api/sessions/{id}/resume` | `error` | 202 vue ; sinon 409 |
| POST | `/api/sessions/{id}/reopen` | `done`, `error` | 200 vue ; sinon 409 |
| GET | `/api/sessions/{id}/files?path=` | toutes | 200 texte |
| GET | `/api/sessions/{id}/download` | `done` | 200 zip ; sinon 409 |

## Endpoints

### `GET /api/health`
`{"status": "ok", "version": "1.0.0"}`. Ne fait aucun appel externe. Utilisé par le healthcheck Docker.

### `GET /api/config`
Public (aucune donnée sensible) :

```json
{
  "version": "1.0.0",
  "auth_required": true,
  "models": {"discovery": "claude-sonnet-5-5", "build": "claude-opus-5-5"},
  "models_ok": true,
  "retention_days": 0,
  "demo_mode": false
}
```

`models_ok` : résultat de la vérification des modèles faite au démarrage (`true`, `false`, ou `null` si non vérifiée — clé absente ou mode démo). Si `false`, le front affiche un bandeau « Modèle introuvable ou clé API invalide : vérifiez le fichier .env ».

### `POST /api/login`
Corps `{"password": "..."}`. 200 `{"ok": true}` ou 401. Au plus 5 échecs par minute et par IP (fenêtre glissante en mémoire) ; au-delà 429. L'IP est celle de `request.client.host` (Uvicorn est lancé avec `--proxy-headers`).

### `GET /api/sessions`
`[{id, title, phase, level, updated_at}]`, tri `updated_at` décroissant.

### `POST /api/sessions`
Crée une session en phase `discovery`. 201 + vue.

### `GET /api/sessions/{id}` — vue de session

Ne renvoie **jamais** `messages`, `build_messages` ni `brief` bruts.

```json
{
  "id": "a1b2c3d4e5f6",
  "title": "Agent de tri des tickets support",
  "phase": "building",
  "level": "equipe",
  "level_reason": "Outil interne quotidien avec intégration Zendesk",
  "chat": [
    {"role": "user", "text": "..."},
    {"role": "assistant", "text": "..."},
    {"role": "system", "text": "Brief validé — construction du dossier lancée. Vous pouvez fermer cette page, elle continue."}
  ],
  "files": [{"path": "docs/00-synthese.md", "bytes": 4210}],
  "events": [{"t": 1764950000.1, "type": "file", "text": "Écrit docs/00-synthese.md (4,1 Ko)"}],
  "summary": null,
  "usage": {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0},
  "cost_usd": null,
  "error": null,
  "updated_at": 1764950000.1
}
```

**Construction de `chat`** — parcourir `session.chat_log` dans l'ordre. `chat_log` est la seule source de l'affichage ; il est alimenté ainsi :

| Moment | Entrée ajoutée à `chat_log` |
|---|---|
| Message utilisateur accepté (découverte ou modification) | `{role: "user", text}` |
| Fin d'un tour de découverte | `{role: "assistant", text}` = textes de tous les messages assistant du tour, joints par `\n\n` (rien si vide) |
| Lancement de construction | `{role: "system", text: note de lancement}` |
| Fin de construction | `{role: "assistant", text: message de fin}` |
| Réouverture de l'entretien | `{role: "system", text: "Entretien rouvert. Dites ce qui doit changer."}` |

En cas d'annulation d'un tour (erreur), les entrées ajoutées par ce tour sont retirées de `chat_log` en même temps que `messages` est restauré.

`cost_usd` : nombre arrondi à 2 décimales si les quatre variables `PRICE_*_PER_MTOK` sont renseignées, sinon `null`. Formule dans `09-observabilite-journalisation.md`.

### `DELETE /api/sessions/{id}`
Annule la tâche de construction si elle existe, attend sa fin, supprime le dossier. 204.

### `POST /api/sessions/{id}/messages`
Corps `{"text": "..."}` ; après `strip()`, 1 à 20 000 caractères, sinon 400.

- Verrou de session déjà pris → 409 « Un message est déjà en cours de traitement. »
- Phase `discovery` → réponse `text/event-stream` (ci-dessous).
- Phase `done` → lance une construction de modification (`06-agent-construction.md`) ; 202 + vue.
- Phases `building`, `error` → 409.

### `POST /api/sessions/{id}/resume`
Phase `error` avec un brief présent → relance la construction ; 202 + vue. Sinon 409.

### `POST /api/sessions/{id}/reopen`
Phases `done` ou `error` → repasse en `discovery` pour corriger le brief (`05-agent-decouverte.md`, section Réouverture). 200 + vue. Les fichiers déjà générés sont conservés. Sinon 409.

### `GET /api/sessions/{id}/files?path=docs/00-synthese.md`
Contenu brut, `text/plain; charset=utf-8`. Chemin validé par `safe_rel_path` (400 si refusé, 404 si absent).

### `GET /api/sessions/{id}/download`
Phase `done` uniquement. `application/zip`, `Content-Disposition: attachment; filename="<project_name>.zip"`. Contenu : `<project_name>/…` (tous les fichiers de `output/`) + `<project_name>/FDE-MANIFEST.json` généré à la volée (`06-agent-construction.md`, section Manifeste). Zip construit en mémoire (`io.BytesIO`, compression deflate).

## Flux SSE de l'entretien

Chaque événement : `data: <json>\n\n`. Schéma : `schemas/sse-events.schema.json`.

| `type` | Champs | Moment |
|---|---|---|
| `text` | `text` | Morceau de texte du FDE |
| `level` | `level`, `reason` | Après un `set_level` |
| `build_started` | — | Après un `start_build` accepté |
| `error` | `message` | Erreur ; le tour est annulé côté serveur |
| `done` | — | Toujours le dernier événement, y compris après `error` ou `build_started` |

Entre deux appels modèle d'un même tour, émettre `{"type":"text","text":"\n\n"}` si du texte a déjà été émis, pour séparer les paragraphes.

**Keep-alive** : si aucun événement n'a été émis depuis 15 s, envoyer la ligne de commentaire `: ping\n\n` (ignorée par le front).

En-têtes : `Content-Type: text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`.

**Mise en œuvre** : le tour s'exécute dans une tâche `asyncio` qui pousse ses événements dans une `asyncio.Queue` ; le générateur de la réponse lit la file avec un délai de 15 s (→ ping). Si le client se déconnecte, la tâche du tour **continue jusqu'au bout** (le résultat sera visible au rechargement) ; elle n'est annulée qu'en cas d'erreur.

## Suivi pendant la construction

Pas de SSE : le front interroge `GET /api/sessions/{id}` toutes les 2,5 s tant que `phase == "building"`.

## Fichiers statiques

Après toutes les routes `/api`, monter `StaticFiles(directory=config.FRONTEND_DIR, html=True)` sur `/`. Les réponses statiques portent `Cache-Control: no-cache` (le front n'a pas de noms de fichiers versionnés).
