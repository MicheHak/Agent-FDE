# 06 — Agent, phase 2 : Construction (Delta)

## Paramètres d'appel

| Paramètre | Valeur |
|---|---|
| Modèle | `MODEL_BUILD` (défaut `claude-opus-5-5`) |
| `max_tokens` | `BUILD_MAX_TOKENS` (défaut 16000) |
| `system` | Un bloc texte = `prompts/build-system.md` + `"\n\n"` + `blueprints.render(level)`, avec `cache_control` éphémère |
| `tools` | Contenu de `schemas/tools-build.json` |
| `messages` | `llm.with_cache(session.build_messages)` |
| Appel | `client.messages.stream(...)`, vider `text_stream`, puis `get_final_message()` (le streaming évite les délais d'expiration des longues générations) |

Au lancement, enregistrer `session.prompt_versions["build"]` (SHA-256 tronqué à 8 caractères du fichier de prompt).

## Lancement et file d'attente

```
build.start(session_id, instruction = null):
    si tasks[session_id] existe et n'est pas terminée: lever Conflit (409)
    tasks[session_id] = asyncio.create_task(_guarded(session_id, instruction))

_guarded(session_id, instruction):
    si le sémaphore est plein: événement de journal "build" : "En file d'attente (constructions simultanées : <MAX_CONCURRENT_BUILDS>)"
    async with semaphore(MAX_CONCURRENT_BUILDS):
        await run_build(session_id, instruction)
```

Le dictionnaire `tasks` garde une référence forte à chaque tâche ; l'entrée est retirée par un `add_done_callback`.

## Message de lancement (premier message de `build_messages`)

```
# Brief validé

```json
<brief en JSON indenté>
```

Niveau : **<level>**. Le fichier docs/brief-valide.json est déjà écrit.
<si d'autres fichiers existent déjà dans output/ (réouverture) :>
Un dossier existe déjà pour une version précédente du brief. Fichiers présents :
<liste chemin + taille>
Relis ce qui est nécessaire avec read_file, mets à jour tous les fichiers touchés par le nouveau brief, supprime ceux devenus inutiles, puis appelle finalize.
<sinon :>
Construis maintenant le dossier complet en suivant le plan du niveau, puis appelle finalize.
```

## Algorithme

```
run_build(session_id, instruction):
    s = charger(session_id)
    s.phase = "building" ; s.error = null ; s.build_tokens = 0 ; s.build_count += 1
    si s.build_messages est vide:
        s.build_messages = [{role: user, content: [{type: text, text: message_de_lancement(s)}]}]
    si le dernier message est assistant: le retirer                # reprise après coupure au milieu d'un tour
    si instruction:
        t = "Demande de modification du client : " + instruction + "\n" +
            "Mets à jour les fichiers concernés (docs, code et configuration doivent rester cohérents), " +
            "ajoute une entrée dans CHANGELOG.md s'il existe, puis rappelle finalize."
        ajouter le bloc {type: text, text: t} au dernier message user (ou créer un message user s'il n'y en a pas en dernier)
        s.chat_log.append({role: user, text: instruction})
        événement "build" : "Modification demandée"
    sauvegarder
    debut = maintenant

    pour tour dans 1..MAX_BUILD_TURNS:
        si compacter(s.build_messages): log build.compacted
        final = appel modèle
        cumuler l'usage dans s.usage
        s.build_tokens += usage.input_tokens + usage.cache_creation_input_tokens + usage.output_tokens
        log build.turn
        content = llm.to_dicts(final.content)
        note = null
        si final.stop_reason == "max_tokens" et le dernier bloc est un tool_use:
            retirer ce bloc
            note = "Ta dernière écriture a été coupée par la limite de tokens. Réécris ce fichier en plusieurs parties : write_file, puis write_file avec append=true."
        si content est vide: content = [{type: text, text: "(réponse vide)"}]
        s.build_messages.append({role: assistant, content})
        pour chaque bloc text non vide (hors "(réponse vide)"): événement "note" (200 premiers caractères, sur une ligne)

        tool_uses = blocs tool_use de content
        si aucun tool_use:
            relance = note ou "Continue : utilise les outils pour écrire les fichiers restants, puis appelle finalize."
            s.build_messages.append({role: user, content: [{type: text, text: relance}]})
            sauvegarder
        sinon:
            results = [] ; fini = false
            pour chaque tool_use, dans l'ordre:
                (texte, is_error, termine) = tools.execute(s, name, input)       # ne lève jamais : toute exception -> is_error
                results.append({type: tool_result, tool_use_id: id, content: texte, is_error})
                fini = fini ou termine
            si note: results.append({type: text, text: note})
            s.build_messages.append({role: user, content: results})
            sauvegarder
            si fini:
                s.phase = "done" ; s.summary = input du finalize accepté
                s.chat_log.append({role: assistant, text: message_de_fin(s.summary)})
                événement "done" : "Dossier validé" ; log build.done ; sauvegarder ; retourner

        si s.build_tokens > MAX_BUILD_TOKENS_TOTAL:
            échec("Budget de tokens de la construction atteint. Cliquez sur « Reprendre » pour continuer, ou augmentez MAX_BUILD_TOKENS_TOTAL.")
            retourner

    échec("Nombre maximal de tours atteint. Cliquez sur « Reprendre » pour continuer.")

échec(message): s.phase = "error" ; s.error = message ; événement "error" ; log ; sauvegarder

Autour de tout run_build :
    asyncio.CancelledError -> relancer l'exception sans rien sauvegarder
    autre exception        -> log build.error avec trace ; échec(message_utilisateur(exception), même table que 05, avec MODEL_BUILD)
```

Reprise (`POST /resume`) : `build.start(session_id)` sans instruction ; `build_tokens` repart de zéro, l'historique est conservé.

### `message_de_fin(summary)`

````
**Dossier prêt.**

<resume>

**À compléter par vous :**
- <élément>
- …

**Pour déployer :**
```bash
<commande>
<commande>
```
````

Sections « À compléter » et « Pour déployer » omises si leur liste est vide.

## Outils — `tools.execute(session, name, input) -> (texte, is_error, termine)`

### `write_file` — `path`, `content`, `append` (défaut `false`)
1. `rel = safe_rel_path(path)` ; refus → erreur avec la raison.
2. `rel == "docs/brief-valide.json"` → erreur « Ce fichier est géré par le serveur. »
3. Fichier nouveau et `len(session.files) >= MAX_FILES` → erreur « Nombre maximal de fichiers atteint (<n>). »
4. Taille finale en octets UTF-8 (existant + ajout si `append`) > `MAX_FILE_BYTES` → erreur « Fichier trop gros (<n> octets, maximum <max>) : découpe-le en modules. »
5. Créer les dossiers parents ; écrire en UTF-8, fins de ligne `\n` ; mode ajout si `append`.
6. Mettre à jour `session.files` (liste triée par chemin, `bytes` = taille réelle sur disque).
7. Événement `file` : « Écrit <path> (<taille>) » ou « Complété <path> (<taille>) ». Taille lisible : `< 1024` → « n o », sinon « n,n Ko » avec virgule décimale.
8. Résultat : `OK — <path> (<octets> octets)`.

### `read_file` — `path`
Contenu du fichier ; au-delà de 60 000 caractères, tronquer et ajouter `\n[… tronqué, <n> caractères au total]`. Absent → erreur « Fichier introuvable : <path> ».

### `list_files`
Une ligne par fichier `<path>  <octets>` ; aucun → « (aucun fichier) ».

### `delete_file` — `path`
Supprime et met à jour `session.files`. Refusé sur `docs/brief-valide.json`. Absent → erreur.

### `finalize` — `resume`, `a_completer_par_le_client`, `commandes_deploiement`
`erreurs = blueprints.validate(output_dir, session.level)`.
- Erreurs → `is_error = true`, texte = « Le dossier n'est pas encore conforme : » + une erreur par ligne (30 au plus, puis « … et <n> autres ») ; événement `note` : « Validation refusée : <n> points à corriger » ; log `build.finalize_rejected` ; `termine = false`.
- Aucune → « Dossier validé. », `termine = true`.

Si un même message contient `finalize` et d'autres outils, tous sont exécutés dans l'ordre ; `finalize` valide donc l'état après les écritures qui le précèdent.

### `safe_rel_path(path) -> str` (lève `ValueError` avec un message en français)

Utilisée par tous les outils et par `GET /files`.

1. Type chaîne, non vide après `strip()`, 200 caractères max, aucun caractère de contrôle (code < 32) ni `\x7f`.
2. Remplacer `\` par `/`.
3. Tant que la chaîne commence par `./`, retirer ces deux caractères. **Ne pas utiliser `lstrip("./")`**, qui transformerait `.env.example` en `env.example`.
4. Refuser si la chaîne commence par `/` ou correspond à `^[A-Za-z]:`.
5. Découper sur `/` ; refuser tout segment vide, `.` ou `..`.
6. Refuser si le dernier segment est exactement `.env` ou commence par `.env.` sans être `.env.example` (aucun fichier de secrets dans le dossier).
7. Vérifier `(output_dir / rel).resolve().is_relative_to(output_dir.resolve())`.

## Compaction de l'historique

`compacter(messages) -> bool`, appelée avant chaque appel modèle. Si `len(json.dumps(messages)) <= COMPACT_CHARS` : ne rien faire. Sinon, dans tous les messages **sauf le premier et les 8 derniers** :

- bloc `tool_use` nommé `write_file` dont `input.content` dépasse 400 caractères → remplacer `input.content` par `[compacté] <n> caractères écrits dans <path> — utilise read_file pour relire.`
- bloc `tool_result` dont `content` dépasse 2 000 caractères → `[compacté] résultat long retiré — relis le fichier si besoin.`

La compaction est écrite dans la session (définitive). Elle est idempotente : un contenu déjà compacté fait moins de 400 caractères.

## Manifeste du zip

`FDE-MANIFEST.json`, généré au téléchargement, à la racine du dossier dans le zip (jamais écrit dans `output/`) :

```json
{
  "generator": "Agent FDE",
  "generator_version": "1.0.0",
  "generated_at": "2026-12-05T19:42:10Z",
  "project_name": "tri-tickets-support",
  "level": "equipe",
  "models": {"discovery": "claude-sonnet-5-5", "build": "claude-opus-5-5"},
  "prompt_versions": {"discovery": "3fa1c2d4", "build": "9be07a11"},
  "build_count": 1,
  "file_count": 33,
  "usage": {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
}
```

## Erreurs de l'API Anthropic

- Client créé avec `AsyncAnthropic(max_retries=4, timeout=600)` : le SDK réessaie les erreurs 429, 529 et 5xx avec attente exponentielle.
- Après épuisement des tentatives : session en `error`, reprenable, avec le message de la table de `05-agent-decouverte.md`.

## Cycle de vie des tâches

| Événement | Action |
|---|---|
| Démarrage de l'application | `storage.recover_interrupted()` : toute session en `building` passe en `error` avec « Construction interrompue (redémarrage du serveur). Cliquez sur « Reprendre ». » |
| Arrêt de l'application | Annuler les tâches en cours (elles seront récupérées au démarrage suivant) |
| Suppression ou réouverture d'une session | `task.cancel()` puis `await` de la tâche (en ignorant `CancelledError`) avant de continuer |
