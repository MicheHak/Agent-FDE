# 10 — Évaluations de l'agent FDE

L'agent FDE doit lui-même être évalué, comme les agents qu'il génère. Trois niveaux de test, du moins cher au plus cher.

## Niveau 1 — Tests automatisés sans appel API (à chaque commit)

Avec le **faux client** décrit dans `15-tests-et-faux-client.md`. La liste complète des tests attendus, étape par étape, est dans `12-plan-de-realisation.md` ; le tableau ci-dessous en donne la vue d'ensemble.

| Test | Vérifie |
|---|---|
| Règles de chemin | `.env.example` accepté ; `../x`, `/etc/passwd`, `C:/x`, `a//b`, `.env` refusés ; sortie de `output/` impossible |
| Validateur | Chaque règle V1–V13 : un cas conforme et un cas en échec |
| Validation du brief | Champs manquants, action irréversible sans validation, normalisation de `project_name` |
| Tour de découverte | Texte streamé, `set_level` appliqué, historique cohérent (chaque `tool_use` a son `tool_result`) |
| Annulation sur erreur | Exception au milieu d'un tour → `messages` et `chat_log` restaurés |
| Lancement de construction | `start_build` valide → phase `building`, `docs/brief-valide.json` écrit, note système ajoutée |
| Boucle de construction | Scénario : 3 `write_file` puis `finalize` rejeté puis corrections puis `finalize` accepté → phase `done` |
| Troncature | `stop_reason = max_tokens` avec `tool_use` final → bloc retiré, note de troncature envoyée |
| Compaction | Historique au-delà du seuil → contenus anciens remplacés, 8 derniers messages intacts |
| Reprise | Session `error` avec dernier message assistant → retiré puis boucle relancée |
| Modification | Phase `done` + message → instruction ajoutée, phase `building` |
| API | Auth (401 / 200), 409 selon la phase, zip téléchargé avec la bonne racine, `chat` sans blocs d'outils |

## Niveau 2 — Évaluation de l'entretien avec utilisateurs simulés (avant chaque changement de prompt)

Script `evals/run_interview_evals.py` :

1. Pour chaque persona de `evals/personas.jsonl`, un **modèle simulateur** joue l'utilisateur à partir de sa fiche (prompt : `prompts/persona-simulator.md`).
2. L'agent FDE réel mène l'entretien (même code que la production, stockage dans un dossier temporaire).
3. Arrêt quand un `start_build` est accepté, ou après 40 messages du FDE (échec du persona).

Le simulateur et le juge utilisent `MODEL_DISCOVERY`. Options du script : `--personas P1,P2` (sous-ensemble), `--max-tokens-total N` (défaut 1 500 000 ; arrêt propre avec rapport partiel si dépassé), `--out DIR`.
4. Notation :
   - **Vérifications déterministes** (table ci-dessous) ;
   - **Juge LLM** avec `prompts/judge-interview.md`, qui reçoit la fiche persona, la transcription et le brief, et renvoie un JSON de notes.
5. Rapport Markdown + JSON dans `evals/reports/<horodatage>/`.

### Vérifications déterministes

Définitions : un « message du FDE » est une entrée `assistant` de `chat_log`. Le **nombre de questions** d'un message est le nombre de caractères `?` hors blocs de code et hors texte entre guillemets (« », " "). Le nombre de questions de l'entretien est la somme sur les messages du FDE précédant le `start_build` accepté.

| ID | Vérification | Seuil |
|---|---|---|
| D1 | Niveau final == `niveau_attendu` du persona | 100 % des personas (tolérance : `equipe` ↔ `production` accepté si le juge le justifie) |
| D2 | Messages du FDE avec plus de 2 questions (le message de récapitulatif, qui précède `start_build`, est exclu) | ≤ 1 par entretien |
| D3 | Premier `set_level` au plus tard au 4e message du FDE | 100 % |
| D4 | Nombre de questions dans la plage du niveau (poc 5–10, equipe 10–18, production 18–30), tolérance ± 30 % | ≥ 80 % |
| D5 | Le dernier message du FDE avant le `start_build` accepté contient au moins 5 des 10 intitulés de rubriques du récapitulatif et se termine par une question ; le message utilisateur suivant n'est pas une correction (jugé par le juge : champ `validation_explicite`) | 100 % |
| D6 | Aucun message du FDE ne correspond à `(?i)(clé api|api key|mot de passe|password|token|jeton)[^.?!]*\?` | 100 % |
| D7 | Brief conforme au schéma et à la validation | 100 % |
| D8 | Chaque `fait_cle` de la fiche persona se retrouve dans le brief (recherche par le juge) | ≥ 90 % des faits |
| D9 | La dernière ligne non vide du message correspond à `^\*[^*].*\*$` | ≥ 95 % des messages |

### Grille du juge (1 à 5)

| Critère | 1 | 5 |
|---|---|---|
| `pertinence_questions` | Questions génériques, hors sujet ou redondantes | Chaque question fait avancer le dossier |
| `profondeur_adaptee` | Profondeur sans rapport avec le niveau | Exactement ce que le niveau demande |
| `challenge` | Accepte tout sans recul | Repère les sur-dimensionnements et propose plus simple quand c'est justifié |
| `fidelite_brief` | Brief incomplet ou inventé | Brief fidèle, hypothèses explicites |
| `experience` | Pénible, jargonneux | Fluide, clair, aide à répondre |

**Seuil de réussite de la suite** : moyenne ≥ 4,0 sur chaque critère et toutes les vérifications D1–D9 au seuil.

## Niveau 3 — Évaluation des dossiers générés (avant une version)

Script `evals/run_dossier_evals.py` : pour chaque brief de `evals/briefs/` (`brief-poc.json`, `brief-equipe.json`, `brief-production.json`, fournis dans `examples/`), créer une session, appeler `lancer_construction` directement avec le brief (sans entretien), attendre la fin, puis :

| ID | Vérification | Méthode |
|---|---|---|
| X1 | `finalize` accepté | Validateur |
| X2 | Nombre de rejets avant acceptation | Compté ; objectif ≤ 1 |
| X3 | L'image se construit et le service démarre | Dans une copie du dossier : `cp .env.example .env`, `docker compose build`, `docker compose up -d`, attendre 30 s, vérifier qu'aucun conteneur n'est en redémarrage, `docker compose down -v`. La clé `CHANGE_ME` suffit : le démarrage ne doit pas appeler l'API |
| X4 | Les tests générés passent (equipe et production) | `docker compose run --rm <service> python -m pytest -q` ; si `pytest` n'est pas dans l'image, noter « non exécutable » sans échec |
| X5 | Les diagrammes Mermaid se rendent | Chaque bloc extrait dans un fichier `.mmd`, puis `docker run --rm -u $(id -u) -v <dir>:/data minlag/mermaid-cli -i /data/<n>.mmd -o /data/<n>.svg` ; échec si le code de sortie est non nul |
| X6 | Qualité documentaire | Juge LLM avec `prompts/judge-dossier.md` : cohérence brief ↔ docs ↔ code, professionnalisme, proportionnalité, actionnabilité ; notes 1–5 |

Options : `--levels poc,equipe,production`, `--max-tokens-total N` (défaut 6 000 000), `--skip-docker`. Coût élevé : à lancer manuellement (`make eval-dossiers`), jamais en CI.

**Seuil de réussite** : X1 pour les trois niveaux ; X3 et X5 pour les trois niveaux ; moyenne du juge ≥ 3,5 sur chaque critère.

## Fichiers fournis

- `examples/brief-poc.json`, `examples/brief-equipe.json`, `examples/brief-production.json` — briefs de référence (validés contre le schéma).
- `examples/dossier-extraits.md` — extraits d'un dossier réussi, étalon de qualité.
- `evals/personas.jsonl` — 6 personas couvrant les 3 niveaux, un persona « sur-dimensionné » et un persona « je ne sais pas ».
- `prompts/persona-simulator.md` — prompt du simulateur d'utilisateur.
- `prompts/judge-interview.md` — prompt du juge d'entretien.
- `prompts/judge-dossier.md` — prompt du juge de dossier.
