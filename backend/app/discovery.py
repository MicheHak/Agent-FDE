"""Phase de découverte : tour d'entretien, validation du brief, lancement de la construction."""

import copy
import json
import logging
import re
import time
import unicodedata
from collections.abc import Callable

from jsonschema import Draft202012Validator

from app import build, config, llm, prompts, storage, tools
from app.logging_setup import log

logger = logging.getLogger(__name__)

MAX_MODEL_CALLS = 6
MAX_SCHEMA_ERRORS = 10
LEVELS = ("poc", "equipe", "production")
EMPTY_REPLY = "(réponse vide)"
TRUNCATED_NOTE = (
    "Ton appel d'outil a été coupé par la limite de tokens. "
    "Rappelle l'outil avec des formulations plus courtes."
)
SILENT_ASK_ERROR = (
    "Questions non affichées : ton message ne contient aucune phrase pour l'utilisateur. "
    "Écris maintenant cette phrase (les outils sont désactivés pour ta prochaine réponse) : "
    "reprends sa dernière réponse ou explique la question, puis termine par la ligne d'avancement. "
    "Tu rappelleras ask_user juste après."
)
ASK_AGAIN_NOTE = (
    "Ta phrase est affichée. Rappelle maintenant ask_user avec tes questions, sans la répéter ; "
    "si ta phrase pose déjà la question, termine sans rien écrire."
)
# Après un refus, l'appel suivant se fait sans outils : le modèle doit écrire sa phrase.
NO_TOOLS = {"type": "none"}
SILENT_REPLY_NOTE = (
    "Ton message ne contient aucune phrase pour l'utilisateur, seulement la ligne d'avancement. "
    "Écris ta réponse : une phrase qui reprend ce qu'il a dit, puis ta question."
)
BUILD_NOTE = "Brief validé — construction du dossier lancée. Vous pouvez fermer cette page, elle continue."
REOPEN_NOTE = "Entretien rouvert. Dites ce qui doit changer."

ASK_TYPES = ("single", "multi", "scale", "yesno")
ASK_TOOL = "ask_user"
ASK_NOTE = "Questions affichées à l'utilisateur. Attends sa réponse."

Emit = Callable[[dict], None]


def _check_question(q: object, index: int) -> tuple[dict | None, str | None]:
    """Question normalisée (allow_other par défaut à vrai) ou message d'erreur."""
    label = f"Question {index}"
    if not isinstance(q, dict):
        return None, f"{label} : objet attendu."
    for name in ("id", "text"):
        if not isinstance(q.get(name), str) or not q[name].strip():
            return None, f"{label} : le champ {name} est obligatoire."
    kind = q.get("type")
    if kind not in ASK_TYPES:
        return None, f"{label} : type invalide, choisis parmi {', '.join(ASK_TYPES)}."
    out = {k: q[k] for k in ("id", "text", "type", "unit") if k in q}
    out["allow_other"] = q.get("allow_other", True)
    if not isinstance(out["allow_other"], bool):
        return None, f"{label} : allow_other doit être un booléen."
    if kind in ("single", "multi"):
        options = q.get("options")
        ok = isinstance(options, list) and 2 <= len(options) <= 8
        if not ok or not all(isinstance(o, str) and o.strip() for o in options):
            return None, f"{label} : options (2 à 8 textes non vides) obligatoires pour {kind}."
        out["options"] = options
    if kind == "scale":
        nums = [q.get(k) for k in ("min", "max")]
        if not all(isinstance(n, int) and not isinstance(n, bool) for n in nums) or nums[0] >= nums[1]:
            return None, f"{label} : scale exige min et max entiers avec min < max."
        step = q.get("step", 1)
        if not isinstance(step, int) or isinstance(step, bool) or step < 1:
            return None, f"{label} : step doit être un entier positif."
        out.update(min=nums[0], max=nums[1], step=step)
    return out, None


def validate_ask(args: dict) -> tuple[list[dict], str | None]:
    """Questions validées, ou message d'erreur renvoyé au modèle."""
    questions = args.get("questions")
    if not isinstance(questions, list) or not 1 <= len(questions) <= 2:
        return [], "questions : fournis 1 ou 2 questions."
    checked = []
    for i, q in enumerate(questions, 1):
        item, error = _check_question(q, i)
        if error:
            return [], error
        checked.append(item)
    if len({q["id"] for q in checked}) != len(checked):
        return [], "Les identifiants de questions doivent être distincts."
    return checked, None


def _schema_errors(brief: dict) -> list[str]:
    path = prompts.RESOURCES_DIR / "brief.schema.json"
    validator = Draft202012Validator(json.loads(path.read_text(encoding="utf-8")))
    errors = sorted(validator.iter_errors(brief), key=lambda e: e.json_path)
    return [
        f"{'.'.join(str(p) for p in e.absolute_path) or '(racine)'} : {e.message}"
        for e in errors[:MAX_SCHEMA_ERRORS]
    ]


def _business_errors(brief: dict) -> list[str]:
    """Règles B1 à B4 ; les types incorrects sont déjà signalés par le schéma."""
    errors = [
        f"Le champ {name} est vide."
        for name in ("project_name", "titre", "resume", "probleme")
        if isinstance(brief.get(name), str) and not brief[name].strip()
    ]
    level, cases = brief.get("level"), brief.get("cas_exemples")
    minimum = 2 if level == "poc" else 3
    if level in LEVELS and isinstance(cases, list) and len(cases) < minimum:
        errors.append(
            f"Il faut au moins {minimum} cas_exemples pour le niveau {level} (reçu : {len(cases)})."
        )
    if level == "production" and not all(
        str(brief.get(name) or "").strip() for name in ("conformite", "exploitation")
    ):
        errors.append("Le niveau production exige les champs conformite et exploitation.")
    actions = brief.get("actions_et_autonomie")
    for action in actions if isinstance(actions, list) else []:
        if (
            isinstance(action, dict)
            and action.get("type") == "irreversible"
            and action.get("validation_humaine") is not True
        ):
            errors.append(
                f"L'action « {action.get('action', '')} » est irréversible : "
                "passe validation_humaine à true et indique le valideur."
            )
    return errors


def validate_brief(brief: dict) -> list[str]:
    return _schema_errors(brief) + _business_errors(brief)


def normalize_project_name(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name.lower())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    slug = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")
    return slug[:40].strip("-") or "agent-ia"


def add_user_message(messages: list[dict], text: str) -> None:
    """Ajoute le message sans jamais créer deux messages `user` consécutifs."""
    if not messages or messages[-1]["role"] != "user":
        messages.append({"role": "user", "content": text})
        return
    last = messages[-1]
    if isinstance(last["content"], str):
        last["content"] = [{"type": "text", "text": last["content"]}]
    last["content"].append({"type": "text", "text": text})


def launch_build(session: dict, brief: dict) -> None:
    session["brief"] = brief
    session["level"] = brief["level"]
    session["title"] = brief["titre"]
    target = storage.out_dir(session["id"]) / tools.SERVER_MANAGED
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(json.dumps(brief, ensure_ascii=False, indent=2).encode("utf-8"))
    tools.set_file(session, tools.SERVER_MANAGED, target.stat().st_size)
    session["chat_log"].append({"role": "system", "text": BUILD_NOTE})
    session["build_messages"] = []
    session["phase"] = "building"
    session["error"] = None
    build.init_progress(session)
    storage.add_event(session, "build", f"Construction lancée (niveau {brief['level']})")
    storage.save(session)
    log(
        logger,
        "discovery.build_started",
        session_id=session["id"],
        project_level=brief["level"],
        project_name=brief["project_name"],
    )
    build.start(session["id"])


async def reopen(session: dict) -> None:
    await build.cancel(session["id"])
    session["phase"] = "discovery"
    session["error"] = None
    session["chat_log"].append({"role": "system", "text": REOPEN_NOTE})
    storage.save(session)


def _set_level(session: dict, args: dict, emit: Emit) -> tuple[str, bool]:
    level, reason = args.get("level"), str(args.get("raison") or "")
    if level not in LEVELS:
        return f"Niveau invalide : choisis parmi {', '.join(LEVELS)}.", True
    session["level"], session["level_reason"] = level, reason
    storage.add_event(session, "level", f"Niveau fixé : {level}")
    log(logger, "discovery.level", session_id=session["id"], project_level=level)
    emit({"type": "level", "level": level, "reason": reason})
    return f"Niveau enregistré : {level}.", False


def _ask(session: dict, args: dict, emit: Emit, silent: bool = False) -> tuple[str, bool]:
    questions, error = validate_ask(args)
    if error:
        return error, True
    if silent:
        log(logger, "discovery.silent_ask", session_id=session["id"])
        return SILENT_ASK_ERROR, True
    session["pending_ask"] = questions
    emit({"type": "ask", "questions": questions})
    return ASK_NOTE, False


def _run_tools(
    session: dict, tool_uses: list[dict], emit: Emit, silent: bool = False
) -> tuple[list[dict], dict | None]:
    """Un tool_result par tool_use, dans l'ordre ; renvoie aussi le brief accepté.

    `silent` : le tour n'a encore aucune phrase pour l'utilisateur, `ask_user` est refusé.
    """
    results, brief = [], None
    for use in tool_uses:
        name, args = use["name"], use["input"]
        is_error = False
        if name == "set_level":
            content, is_error = _set_level(session, args, emit)
        elif name == ASK_TOOL:
            content, is_error = _ask(session, args, emit, silent)
        elif name == "start_build":
            errors = validate_brief(args)
            if errors:
                content, is_error = "\n".join(errors), True
                log(logger, "discovery.brief_invalid", session_id=session["id"], errors=len(errors))
            else:
                brief = {**args, "project_name": normalize_project_name(args["project_name"])}
                content = "Brief validé, construction lancée."
        else:
            content, is_error = f"Outil inconnu : {name}", True
        result = {"type": "tool_result", "tool_use_id": use["id"], "content": content}
        if is_error:
            result["is_error"] = True
        results.append(result)
    return results, brief


async def _call_model(
    session: dict, emit: Emit, tool_choice: dict | None = None
) -> tuple[list[dict], str | None]:
    """Un appel en flux ; renvoie (blocs à stocker, note de troncature éventuelle)."""
    session["prompt_versions"].setdefault("discovery", prompts.version("discovery-system"))
    started = time.monotonic()
    final = await llm.stream_message(
        model=config.MODEL_DISCOVERY,
        max_tokens=config.DISCOVERY_MAX_TOKENS,
        system=llm.system_block(prompts.load("discovery-system")),
        messages=llm.with_cache(session["messages"]),
        tools=prompts.tools("discovery") + prompts.tools("ask"),
        on_text=lambda chunk: emit({"type": "text", "text": chunk}),
        tool_choice=tool_choice,
    )
    llm.add_usage(session, final.usage)
    log(
        logger,
        "discovery.call",
        session_id=session["id"],
        tokens_in=final.usage.input_tokens,
        tokens_out=final.usage.output_tokens,
        cache_read=getattr(final.usage, "cache_read_input_tokens", None) or 0,
        duration_ms=int((time.monotonic() - started) * 1000),
        stop_reason=final.stop_reason,
    )
    content, note = llm.to_dicts(final.content), None
    if final.stop_reason == "max_tokens" and content and content[-1]["type"] == "tool_use":
        content.pop()
        note = TRUNCATED_NOTE
    return content or [{"type": "text", "text": EMPTY_REPLY}], note


PROGRESS_LINE = re.compile(r"^\*[^*].*\*$")


def progress_line(session: dict) -> str:
    """Ligne d'avancement (règle D9) construite depuis l'état de la session."""
    level = session.get("level")
    if level not in LEVELS:
        return "*Découverte · niveau à déterminer*"
    answers = sum(1 for m in session["chat_log"] if m["role"] == "user")
    return f"*Découverte · niveau {level} · thèmes couverts {min(answers, 10)}/10*"


def _ends_with_progress(text: str) -> bool:
    lines = [x for x in text.splitlines() if x.strip()]
    return bool(lines) and bool(PROGRESS_LINE.match(lines[-1].strip()))


def has_sentence(texts: list[str]) -> bool:
    """Vrai si un des textes contient autre chose que la ligne d'avancement."""
    return any(
        line.strip() and line.strip() != EMPTY_REPLY and not PROGRESS_LINE.match(line.strip())
        for t in texts
        for line in t.splitlines()
    )


def ensure_progress_line(
    session: dict, content: list[dict], emit: Emit, previous: list[str] | None = None
) -> None:
    """Si le message finit par `ask_user` sans ligne d'avancement, l'ajoute (stocké et diffusé)."""
    idx = next(
        (i for i, b in enumerate(content) if b["type"] == "tool_use" and b["name"] == ASK_TOOL),
        None,
    )
    if idx is None:
        return
    texts = [i for i in range(idx) if content[i]["type"] == "text" and content[i]["text"].strip()]
    if texts:
        if _ends_with_progress(content[texts[-1]]["text"]):
            return
    elif previous and _ends_with_progress(previous[-1]):
        return  # le message du tour se terminait déjà par la ligne
    line = progress_line(session)
    if texts:
        block = content[texts[-1]]
        block["text"] = block["text"].rstrip() + "\n\n" + line
        emit({"type": "text", "text": "\n\n" + line})
    else:
        content.insert(idx, {"type": "text", "text": line})
        emit({"type": "text", "text": line})


async def _converse(session: dict, emit: Emit, texts: list[str]) -> None:
    """Boucle d'au plus MAX_MODEL_CALLS appels ; remplit `texts` avec les réponses."""
    ask_refused = False  # questions refusées faute de phrase : le prochain appel est sans outils
    for call in range(MAX_MODEL_CALLS):
        if texts:
            emit({"type": "text", "text": "\n\n"})
        content, note = await _call_model(session, emit, NO_TOOLS if ask_refused else None)
        written = [
            b["text"]
            for b in content
            if b["type"] == "text" and b["text"].strip() and b["text"] != EMPTY_REPLY
        ]
        tool_uses = [b for b in content if b["type"] == "tool_use"]
        # Garde-fou « tour vide » : jamais un message réduit à la ligne d'avancement
        # (ou à des questions sans un mot), sauf au dernier appel permis.
        silent = not has_sentence(texts + written) and call < MAX_MODEL_CALLS - 1
        asks = any(b["name"] == ASK_TOOL for b in tool_uses)
        if not (silent and asks):
            ensure_progress_line(session, content, emit, texts)
        session["messages"].append({"role": "assistant", "content": content})
        if not silent:
            texts += [
                b["text"]
                for b in content
                if b["type"] == "text" and b["text"].strip() and b["text"] != EMPTY_REPLY
            ]
        if silent and not tool_uses and not note:
            log(logger, "discovery.silent_reply", session_id=session["id"])
            note = SILENT_REPLY_NOTE
        if ask_refused and not silent and not tool_uses:
            ask_refused = False  # la phrase est écrite : les questions peuvent suivre
            note = note or ASK_AGAIN_NOTE
        note_blocks = [{"type": "text", "text": note}] if note else []
        if not tool_uses:
            if not note:
                return
            session["messages"].append({"role": "user", "content": note_blocks})
            continue
        results, brief = _run_tools(session, tool_uses, emit, silent and asks)
        ask_refused = silent and (asks or ask_refused)
        session["messages"].append({"role": "user", "content": results + note_blocks})
        storage.save(session)
        if brief:
            session["pending_ask"] = None
            launch_build(session, brief)
            emit({"type": "build_started"})
            return
        if session.get("pending_ask"):
            return  # le tour s'arrête : l'utilisateur doit répondre


async def discovery_turn(session: dict, user_text: str, emit: Emit) -> None:
    # Copie complète : le message peut s'ajouter à un message existant (réouverture).
    messages_before = copy.deepcopy(session["messages"])
    ask_before = session.get("pending_ask")
    n_log = len(session["chat_log"])
    try:
        session["pending_ask"] = None
        add_user_message(session["messages"], user_text)
        session["chat_log"].append({"role": "user", "text": user_text})
        if session["title"] == "Nouveau projet":
            session["title"] = " ".join(user_text.split())[:60]
        storage.save(session)
        texts: list[str] = []
        await _converse(session, emit, texts)
        if texts:
            reply = {"role": "assistant", "text": "\n\n".join(texts)}
            session["chat_log"].insert(n_log + 1, reply)
        storage.save(session)
    except Exception as exc:
        session["messages"] = messages_before
        session["pending_ask"] = ask_before
        del session["chat_log"][n_log:]
        storage.save(session)
        log(
            logger,
            "discovery.error",
            level=logging.ERROR,
            exc_info=True,
            session_id=session["id"],
            error=type(exc).__name__,
        )
        emit({"type": "error", "message": llm.user_message(exc, "MODEL_DISCOVERY")})
    finally:
        emit({"type": "done"})
