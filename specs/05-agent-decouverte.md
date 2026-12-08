# 05 — Agent, phase 1 : Découverte (Echo)

## Paramètres d'appel

| Paramètre | Valeur |
|---|---|
| Modèle | `MODEL_DISCOVERY` (défaut `claude-sonnet-5-5`) |
| `max_tokens` | `DISCOVERY_MAX_TOKENS` (défaut 8000 — le brief d'un projet `production` est long) |
| `system` | `[{"type": "text", "text": <prompts/discovery-system.md>, "cache_control": {"type": "ephemeral"}}]` |
| `tools` | Contenu de `schemas/tools-discovery.json` (`set_level`, `start_build`) |
| `messages` | `llm.with_cache(session.messages)` : copie où le dernier bloc du dernier message porte `cache_control` éphémère |
| Appel | `client.messages.stream(...)` ; chaque morceau de `text_stream` devient un événement SSE `text` |
| Réflexion étendue | Non activée (ne pas passer de paramètre `thinking`) |

Au premier appel d'une session, enregistrer `session.prompt_versions["discovery"]` = 8 premiers caractères hexadécimaux du SHA-256 du fichier de prompt.

## Algorithme d'un tour

`emit(evt)` pousse un événement dans la file SSE (voir `04-specs-api.md`).

```
discovery_turn(session, user_text, emit):
    n_msg = len(session.messages) ; n_log = len(session.chat_log)      # points de restauration
    ajouter_message_utilisateur(session.messages, user_text)            # voir règle ci-dessous
    session.chat_log.append({role: user, text: user_text})
    si session.title == "Nouveau projet": session.title = user_text[:60] sur une seule ligne
    sauvegarder
    textes = []
    essayer:
        pour i dans 1..6:                                               # au plus 6 appels modèle par tour
            si textes non vide: emit({type: text, text: "\n\n"})
            ouvrir le flux ; pour chaque morceau: emit({type: text, text: morceau})
            final = get_final_message() ; cumuler l'usage ; log discovery.call
            content = llm.to_dicts(final.content)
            note = null
            si final.stop_reason == "max_tokens" et le dernier bloc de content est un tool_use:
                retirer ce bloc
                note = "Ton appel d'outil a été coupé par la limite de tokens. Rappelle l'outil avec des formulations plus courtes."
            si content est vide: content = [{type: text, text: "(réponse vide)"}]
            session.messages.append({role: assistant, content})
            textes += textes non vides des blocs text de content (sauf "(réponse vide)")
            tool_uses = blocs tool_use de content
            si aucun tool_use:
                si note: session.messages.append({role: user, content: [{type: text, text: note}]}) ; continuer
                sortir de la boucle
            results = [] ; brief = null
            pour chaque tool_use, dans l'ordre:
                set_level   -> session.level, session.level_reason = input.level, input.raison
                               événement de journal "level" ; emit({type: level, level, reason})
                               résultat "Niveau enregistré : <level>."
                start_build -> erreurs = valider_brief(input)
                               si erreurs: résultat is_error = true, texte = erreurs jointes par "\n" ; log discovery.brief_invalid
                               sinon: brief = input normalisé ; résultat "Brief validé, construction lancée."
                autre       -> résultat is_error "Outil inconnu : <name>"
            suite = results + ([{type: text, text: note}] si note)
            session.messages.append({role: user, content: suite})
            sauvegarder
            si brief: lancer_construction(session, brief) ; emit({type: build_started}) ; sortir de la boucle
        si textes: session.chat_log.insert(position juste après le message utilisateur du tour,
                                           {role: assistant, text: "\n\n".join(textes)})
        sauvegarder
    en cas d'exception:
        del session.messages[n_msg:] ; del session.chat_log[n_log:] ; sauvegarder
        log discovery.error (avec trace) ; emit({type: error, message: message_utilisateur(exception)})
    finalement:
        emit({type: done})
```

Précisions :

- **Insertion dans `chat_log`** : le texte du FDE doit apparaître avant la note de lancement éventuelle ; d'où l'insertion juste après le message utilisateur du tour plutôt qu'un simple ajout en fin de liste.
- **`ajouter_message_utilisateur(messages, text)`** : si le dernier message est de rôle `user` avec un `content` en liste (cas d'une réouverture, où l'historique se termine par des `tool_result`), ajouter `{type: text, text}` à cette liste ; sinon ajouter `{role: user, content: text}`. But : ne jamais avoir deux messages `user` consécutifs.
- **`message_utilisateur(exception)`** : `AuthenticationError` → « Clé API Anthropic invalide : vérifiez ANTHROPIC_API_KEY. » ; `NotFoundError` → « Modèle introuvable : vérifiez MODEL_DISCOVERY. » ; `RateLimitError` / `APIStatusError` 529 → « L'API Anthropic est saturée, réessayez dans un instant. » ; autre → « Erreur pendant la réponse. Réessayez. »
- **Verrou** : un `asyncio.Lock` par session (dictionnaire en mémoire) ; s'il est déjà pris, l'API répond 409 sans attendre.
- **Six appels épuisés** sans réponse finale : sortir normalement ; le tour se termine avec ce qui a été produit.

### `lancer_construction(session, brief)`

```
session.brief = brief ; session.level = brief.level ; session.title = brief.titre
écrire output/docs/brief-valide.json (JSON indenté, UTF-8) et l'inscrire dans session.files
session.chat_log.append({role: system, text: "Brief validé — construction du dossier lancée. Vous pouvez fermer cette page, elle continue."})
session.build_messages = []          # nouvelle conversation de construction (première fois ou après réouverture)
session.phase = "building" ; session.error = null
événement de journal "build" : "Construction lancée (niveau <level>)"
sauvegarder
build.start(session.id)              # crée la tâche de fond, voir 06
```

## Validation du brief

`valider_brief(input) -> list[str]`. D'abord le schéma `schemas/brief.schema.json` (bibliothèque `jsonschema` ; une erreur par violation, au format « <chemin> : <message> », 10 au plus). Puis :

| # | Règle | Message |
|---|---|---|
| B1 | `project_name`, `titre`, `resume`, `probleme` non vides après `strip()` | `Le champ <nom> est vide.` |
| B2 | `cas_exemples` : au moins 2 en `poc`, 3 sinon | `Il faut au moins <n> cas_exemples pour le niveau <level> (reçu : <m>).` |
| B3 | `level == production` ⇒ `conformite` et `exploitation` non vides | `Le niveau production exige les champs conformite et exploitation.` |
| B4 | Toute action de type `irreversible` a `validation_humaine == true` | `L'action « <action> » est irréversible : passe validation_humaine à true et indique le valideur.` |

**Normalisation** (après validation) : `project_name` → minuscules ; accents retirés (`unicodedata.normalize("NFKD")` puis suppression des diacritiques) ; tout caractère hors `[a-z0-9]` → `-` ; tirets multiples fusionnés ; tirets de bord retirés ; 40 caractères max ; vide → `agent-ia`.

Les erreurs ne sont jamais montrées à l'utilisateur : le modèle corrige et rappelle l'outil dans le même tour.

## Réouverture de l'entretien (`POST /reopen`)

Permet de corriger le brief après livraison ou après une erreur.

```
reopen(session):
    annuler la tâche de construction si elle existe
    session.phase = "discovery" ; session.error = null
    session.chat_log.append({role: system, text: "Entretien rouvert. Dites ce qui doit changer."})
    sauvegarder
```

Rien d'autre ne change : `messages` garde tout l'historique (il se termine par les `tool_result` du dernier `start_build`), les fichiers restent. Le prochain message utilisateur est ajouté par `ajouter_message_utilisateur`. Le FDE reprend, met à jour le récapitulatif, redemande la validation puis rappelle `start_build` ; `lancer_construction` repart alors avec une conversation de construction neuve, et le message de lancement signale les fichiers existants (`06-agent-construction.md`).

## Comportements garantis par le prompt (mesurés par les évals)

| Comportement | Vérification (`10-evaluations.md`) |
|---|---|
| ≤ 2 questions par message | D2 |
| Ligne d'avancement en italique en fin de message | D9 |
| Niveau fixé au plus tard au 4e message du FDE | D3 |
| Récapitulatif + validation explicite avant `start_build` | D5 |
| Pas de demande de secret | D6 |
| Challenge quand pertinent | Persona P4 + critère `challenge` du juge |
| Hypothèses explicites quand l'utilisateur ne sait pas | Persona P5 ; `hypotheses` non vide |

Le prompt est chargé depuis `backend/app/prompts/discovery-system.md` à chaque appel (lecture mise en cache par date de modification), jamais codé en dur.
