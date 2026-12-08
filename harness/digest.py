#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""digest.py — rend lisibles les flux JSONL Claude et Codex d'un tour.

Pourquoi ce fichier existe : avec `claude -p` seul, le CLI n'imprime que son
message final. Au tour 3 de la première session (29/07/2026) le log faisait
29 octets — « Error: Reached max turns (30) » — alors que l'agent avait fait
tout le travail de la tâche A2 sans le commiter. Impossible de savoir où il
en était : il a fallu reconstituer depuis `git status`.

Le flux `--output-format stream-json --verbose` contient au contraire chaque
appel d'outil et une ligne `result` avec le motif d'arrêt. La boucle le garde
brut (`turn-N.jsonl`, qui grossit en direct — on peut l'inspecter pendant le
tour) et en tire ce digest lisible (`turn-N.log`), plus une dernière ligne
machine `HARNESS_RESULT …` que `loop.sh` relit pour décider.

Usage : python harness/digest.py <turn-N.jsonl> [turn-N.err]
        python harness/digest.py --reponse <turn-N.jsonl>

`--reponse` rend la RÉPONSE FINALE de l'agent, intacte. Le digest, lui, écrase
les retours à la ligne et tronque à 2000 caractères : c'est ce qu'on veut pour
relire un tour, jamais pour relayer un rapport d'examen — une liste numérotée de
retouches y devient un paragraphe illisible, et c'est cette liste que le tour
suivant doit corriger.
"""
import json
import re
import sys
from collections import Counter

# Un argument d'outil parlant en une ligne : ce qu'on veut relire six mois plus
# tard, c'est « quel fichier » ou « quelle commande », pas le JSON complet.
ARG_KEYS = ("command", "file_path", "pattern", "path", "prompt", "skill", "url")


def short(value, limit=140):
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def tool_args(payload):
    if not isinstance(payload, dict):
        return ""
    for key in ARG_KEYS:
        if key in payload:
            return short(payload[key])
    return short(json.dumps(payload, ensure_ascii=False))


def final_text(path):
    """Le texte de la ligne `result`, ou à défaut le dernier message de l'agent.

    Le repli compte : quand le CLI meurt sans écrire sa ligne `result`, le
    dernier bloc `text` est tout ce qui reste — et il porte souvent le verdict.
    """
    result, last = None, ""
    with open(path, encoding="utf-8", errors="replace") as stream:
        for raw in stream:
            raw = raw.strip()
            if not raw:
                continue
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            if event.get("type") == "result":
                result = event
            elif event.get("type") == "assistant":
                for block in event.get("message", {}).get("content", []) or []:
                    if block.get("type") == "text" and block.get("text", "").strip():
                        last = block["text"].strip()
            elif event.get("type") == "item.completed":
                item = event.get("item", {}) or {}
                if item.get("type") == "agent_message" and item.get("text", "").strip():
                    last = item["text"].strip()
    # Un arrêt en ERREUR (plafond d'outils atteint…) ne porte dans `result` qu'un
    # message du CLI : le rapport d'un examen coupé est dans le dernier message
    # de l'agent, qui prime alors.
    failed = result is not None and (result.get("subtype") != "success" or result.get("is_error"))
    if result and (result.get("result") or "").strip() and not (failed and last):
        return result["result"].strip()
    return last


def infrastructure_signature(path, err_path=None):
    """Lire les erreurs d'outils, pas les consignes ni les messages de l'agent."""
    errors = []
    with open(path, encoding="utf-8", errors="replace") as stream:
        for raw in stream:
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            item = event.get("item", {}) or {}
            if event.get("type") == "item.completed" and item.get("type") == "command_execution":
                if item.get("status") == "failed" or item.get("exit_code") not in (None, 0):
                    errors.append(str(item.get("aggregated_output", "")))
            if event.get("type") == "user":
                for block in (event.get("message", {}) or {}).get("content", []) or []:
                    if block.get("type") == "tool_result" and block.get("is_error"):
                        errors.append(str(block.get("content", "")))
    if err_path:
        try:
            with open(err_path, encoding="utf-8", errors="replace") as stream:
                errors.append(stream.read())
        except OSError:
            pass
    for error in errors:
        if re.search(r"index\.lock[^\n]*(?:permission denied|access is denied|accès refusé)", error, re.I):
            return "git_index_write_denied"
    return ""


VERDICT_LINE = re.compile(r"^AUDIT_VERDICT: (CLEAN|RETOUCHES [1-9][0-9]*)$")


def normalize_verdict_line(line):
    """Une ligne de verdict, débarrassée de ce que les modèles y ajoutent.

    Mesuré sur la fonction précédente : le gras, les backticks, un point final
    ou un second espace suffisaient à rendre un examen « indisponible ». On
    retire les enveloppes markdown et la ponctuation finale, on replie les
    espaces ; le CONTENU, lui, doit rester exactement CLEAN ou RETOUCHES n.
    """
    text = line.strip()
    text = re.sub(r"^[`*_>#\s-]+", "", text)
    text = re.sub(r"[`*_\s.!;:]+$", "", text)
    text = re.sub(r"\s+", " ", text)
    return re.sub(r"AUDIT_VERDICT\s*:\s*", "AUDIT_VERDICT: ", text)


def audit_verdict(path):
    """Only a successful terminal response can certify a review.

    Le texte examiné est la réponse terminale : la ligne `result` (Claude), ou
    le DERNIER message de l'agent du dernier tour (Codex) — jamais un message
    antérieur, qu'une rétractation sans marqueur aurait pu annuler, jamais une
    sortie d'outil. Dans ce texte, toute ligne qui commence par AUDIT_VERDICT
    (après normalisation) est candidate ; il en faut exactement UNE, canonique.
    Deux candidates — même l'une décorée — sont une contradiction, refusée.
    """
    terminal = None
    last = ""
    with open(path, encoding="utf-8", errors="replace") as stream:
        for raw in stream:
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            kind = event.get("type")
            if kind == "turn.started":
                terminal, last = None, ""
            elif kind == "item.completed":
                item = event.get("item") or {}
                if item.get("type") == "agent_message":
                    last = item.get("text") or ""
            elif kind in ("result", "turn.completed", "turn.failed"):
                terminal = event
    if not terminal:
        return ""
    if terminal["type"] == "result":
        if terminal.get("subtype") != "success" or terminal.get("is_error") is not False:
            return ""
        last = terminal.get("result") or ""
    elif terminal["type"] != "turn.completed":
        return ""
    candidates = [normalize_verdict_line(line) for line in last.splitlines()]
    candidates = [line for line in candidates if line.startswith("AUDIT_VERDICT")]
    if len(candidates) != 1:
        return ""
    match = VERDICT_LINE.match(candidates[0])
    return match.group(0) if match else ""


def audit_verdict_partial(path):
    """Le verdict d'un examen COUPÉ avant sa fin — RETOUCHES seulement.

    Asymétrie voulue : un CLEAN émis avant l'épuisement du plafond approuve un
    travail que l'examinateur n'a pas fini de regarder, il reste refusé
    (`audit_verdict` en est la seule source). Un RETOUCHES, lui, ne certifie
    rien : il liste ce qui a déjà été trouvé, et sous-estime au pire. Le jeter
    faisait payer un examen plein tarif pour zéro résultat.

    Même règle que pour un examen terminé sur le texte lu : le DERNIER message
    de l'agent, jamais un antérieur ni une sortie d'outil, et une seule ligne
    de verdict. Un examen qui a terminé normalement ne passe pas par ici.
    """
    terminal = None
    last = ""
    with open(path, encoding="utf-8", errors="replace") as stream:
        for raw in stream:
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            kind = event.get("type")
            if kind == "turn.started":
                terminal, last = None, ""
            elif kind == "item.completed":
                item = event.get("item") or {}
                if item.get("type") == "agent_message":
                    last = item.get("text") or ""
            elif kind == "assistant":
                texts = [block.get("text") or "" for block in (event.get("message") or {}).get("content", []) or []
                         if block.get("type") == "text"]
                if any(text.strip() for text in texts):
                    last = "\n".join(texts)
            elif kind in ("result", "turn.completed", "turn.failed"):
                terminal = event
    if terminal and terminal.get("type") == "turn.completed":
        return ""
    if terminal and terminal.get("type") == "result":
        if terminal.get("subtype") == "success" and terminal.get("is_error") is False:
            return ""
        # Sur un arrêt en erreur, la ligne `result` porte au mieux un message du
        # CLI (« Reached max turns ») : le dernier message de l'agent prime.
        if not last.strip() and (terminal.get("result") or "").strip():
            last = terminal["result"]
    candidates = [normalize_verdict_line(line) for line in last.splitlines()]
    candidates = [line for line in candidates if line.startswith("AUDIT_VERDICT")]
    if len(candidates) != 1:
        return ""
    match = VERDICT_LINE.match(candidates[0])
    if not match or not match.group(1).startswith("RETOUCHES"):
        return ""
    return match.group(0)


def main():
    if len(sys.argv) < 2:
        print("usage: digest.py <turn-N.jsonl> [turn-N.err]", file=sys.stderr)
        return 2
    if sys.argv[1] in ("--audit-verdict", "--audit-verdict-partial"):
        if len(sys.argv) != 3:
            return 2
        try:
            if sys.argv[1] == "--audit-verdict":
                verdict = audit_verdict(sys.argv[2])
            else:
                verdict = audit_verdict_partial(sys.argv[2])
        except (OSError, TypeError, AttributeError):
            return 1
        if not verdict:
            return 1
        print(verdict)
        return 0
    if sys.argv[1] == "--infra":
        if len(sys.argv) < 3:
            return 2
        try:
            print(infrastructure_signature(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None))
        except OSError:
            return 1
        return 0
    if sys.argv[1] == "--reponse":
        if len(sys.argv) < 3:
            print("usage: digest.py --reponse <turn-N.jsonl>", file=sys.stderr)
            return 2
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass
        try:
            text = final_text(sys.argv[2])
        except OSError:
            return 1
        if not text:
            return 1
        print(text)
        return 0
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:  # python < 3.7 : on fait sans
        pass

    tools = Counter()
    result = {}
    provider = ""
    session = ""
    lines = 0

    # Un même événement `system` se répète parfois des centaines de fois de
    # suite (mesuré le 31/07/2026 : 231 lignes « thinking_tokens » sur les 308
    # d'un tour, soit 75 % du digest — le travail réel était noyé dedans). On
    # garde la PREMIÈRE, qui est le signe de vie, et on résume les suivantes en
    # une ligne : rien n'est perdu du compte, la trace redevient lisible.
    state = {"sub": None, "run": 0}

    def flush_system():
        if state["run"] > 1:
            print("·  … {} ×{} in a row".format(state["sub"], state["run"]))
        state["sub"], state["run"] = None, 0

    with open(sys.argv[1], encoding="utf-8", errors="replace") as stream:
        for raw in stream:
            raw = raw.strip()
            if not raw:
                continue
            lines += 1
            try:
                event = json.loads(raw)
            except ValueError:
                # Le CLI peut mourir en imprimant du texte brut au milieu du
                # flux (« API Error: 529 … ») : on le laisse passer tel quel,
                # c'est précisément la ligne qu'on cherchera.
                flush_system()
                print("!  " + short(raw, 300))
                continue

            kind = event.get("type")
            if kind == "thread.started":
                provider = "openai"
                session = event.get("thread_id", session)
                print("·  Codex: thread {}".format(short(session, 60)))
                continue
            if kind == "system":
                provider = provider or "anthropic"
                session = event.get("session_id", session)
                sub = short(event.get("subtype", ""), 60)
                if sub == state["sub"]:
                    state["run"] += 1
                    continue
                flush_system()
                print("·  system: " + sub)
                state["sub"], state["run"] = sub, 1
                continue

            flush_system()
            if kind == "assistant":
                for block in event.get("message", {}).get("content", []) or []:
                    if block.get("type") == "text":
                        text = block.get("text", "").strip()
                        if text:
                            print("   " + short(text, 400))
                    elif block.get("type") == "tool_use":
                        name = block.get("name", "?")
                        tools[name] += 1
                        print("→  {}: {}".format(name, tool_args(block.get("input"))))
            elif kind == "user":
                for block in event.get("message", {}).get("content", []) or []:
                    if block.get("type") == "tool_result":
                        flag = "error" if block.get("is_error") else "ok"
                        body = block.get("content")
                        if isinstance(body, list):
                            body = " ".join(
                                part.get("text", "") for part in body if isinstance(part, dict)
                            )
                        print("←  {} · {}".format(flag, short(body, 200)))
            elif kind == "result":
                result = event
                provider = provider or "anthropic"
                session = event.get("session_id", session)
            elif kind in ("item.started", "item.updated", "item.completed"):
                item = event.get("item", {}) or {}
                itype = item.get("type", "item")
                if kind == "item.completed" and itype == "agent_message":
                    text = item.get("text", "").strip()
                    if text:
                        print("   " + short(text, 400))
                elif kind == "item.completed" and itype == "command_execution":
                    tools["command"] += 1
                    print("→  command: {}".format(short(item.get("command", ""), 200)))
                elif kind == "item.completed" and itype == "file_change":
                    tools["file_change"] += 1
                    print("→  file_change: {}".format(short(item, 200)))
                elif kind == "item.completed" and itype not in ("reasoning",):
                    print("·  {}: {}".format(itype, short(item, 200)))
            elif kind == "turn.completed":
                provider = "openai"
                result = {
                    "subtype": "success",
                    "is_error": False,
                    "num_turns": 1,
                    "duration_ms": "?",
                    "total_cost_usd": "?",
                    "session_id": session,
                    "usage": event.get("usage", {}) or {},
                }
            elif kind == "turn.failed":
                provider = "openai"
                result = {
                    "subtype": "error_during_execution",
                    "is_error": True,
                    "num_turns": 1,
                    "duration_ms": "?",
                    "total_cost_usd": "?",
                    "session_id": session,
                    "usage": event.get("usage", {}) or {},
                }
                print("!  Codex turn failed: " + short(event, 300))
            else:
                # Types inconnus (p. ex. `rate_limit_event`) : on les montre au
                # lieu de les jeter — c'est exactement le genre de signal qu'on
                # cherche quand un tour se comporte mal.
                print("·  {}: {}".format(kind, short(json.dumps(event, ensure_ascii=False), 200)))

    flush_system()   # une série d'événements système en toute fin de flux
    print("─" * 60)
    if tools:
        print("tools: " + ", ".join("{}×{}".format(n, c) for n, c in tools.most_common()))
    if result:
        text = (result.get("result") or "").strip()
        if text:
            print("final answer:")
            print(short(text, 2000))
    else:
        print("⚠ no `result` line: the CLI died before the end of the turn "
              "({} event(s) received).".format(lines))

    if len(sys.argv) > 2:
        try:
            with open(sys.argv[2], encoding="utf-8", errors="replace") as err:
                content = err.read().strip()
            if content:
                print("stderr:")
                print(short(content, 1000))
        except OSError:
            pass

    # Ligne machine — `loop.sh` la relit (motif d'arrêt, tours consommés).
    # subtype : success | error_max_turns | error_during_execution | (vide si mort)
    usage = result.get("usage", {}) or {}
    input_tokens = usage.get("input_tokens", "?")
    cached_tokens = usage.get("cached_input_tokens",
                              (usage.get("input_tokens_details", {}) or {}).get("cached_tokens", "?"))
    # Claude compte le cache À PART de `input_tokens`, quand OpenAI l'y inclut :
    # sans ces deux champs, un tour réel annonçait 1 % de ses jetons et
    # MAX_TOKENS ne mordait presque jamais (#27).
    cache_write = usage.get("cache_creation_input_tokens")
    cache_read = usage.get("cache_read_input_tokens")
    if isinstance(input_tokens, int) and (isinstance(cache_write, int) or isinstance(cache_read, int)):
        cache_write = cache_write if isinstance(cache_write, int) else 0
        cache_read = cache_read if isinstance(cache_read, int) else 0
        input_tokens += cache_write + cache_read
        cached_tokens = cache_read
    output_tokens = usage.get("output_tokens", "?")
    # `usage` ne couvre que le modèle principal ; `modelUsage` liste CHAQUE
    # modèle appelé par le CLI (le second pèse ~2 % du tour), et c'est sur lui
    # que le coût publié est calculé : les jetons suivent la même base (#30).
    per_model = [m for m in (result.get("modelUsage") or {}).values() if isinstance(m, dict)]
    if per_model and all(isinstance(m.get("inputTokens"), int) and isinstance(m.get("outputTokens"), int) for m in per_model):
        n = lambda m, k: m.get(k) if isinstance(m.get(k), int) else 0
        cached_tokens = sum(n(m, "cacheReadInputTokens") for m in per_model)
        input_tokens = sum(m["inputTokens"] + n(m, "cacheCreationInputTokens") for m in per_model) + cached_tokens
        output_tokens = sum(m["outputTokens"] for m in per_model)
    total_tokens = usage.get("total_tokens", "?")
    if total_tokens == "?" and isinstance(input_tokens, int) and isinstance(output_tokens, int):
        total_tokens = input_tokens + output_tokens
    print("HARNESS_RESULT subtype={} is_error={} num_turns={} duration_ms={} cost_usd={} session={} provider={} input_tokens={} cached_tokens={} output_tokens={} total_tokens={}".format(
        result.get("subtype", "aucun"),
        result.get("is_error", "?"),
        result.get("num_turns", "?"),
        result.get("duration_ms", "?"),
        result.get("total_cost_usd", "?"),
        result.get("session_id", session or "?"),
        provider or "?",
        input_tokens,
        cached_tokens,
        output_tokens,
        total_tokens,
    ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
