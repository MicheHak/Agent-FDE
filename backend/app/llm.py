"""Client Anthropic : appels, cache de prompt, conversion des blocs, usage et coût."""

import copy
import logging
from collections.abc import Callable
from typing import Any

import anthropic

from app import config
from app.logging_setup import log

logger = logging.getLogger(__name__)

_client: Any = None


def get_client() -> Any:
    """Client courant ; le vrai client est créé à la première demande."""
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(api_key=config.ANTHROPIC_API_KEY, max_retries=4, timeout=600)
    return _client


def set_client(client: Any) -> None:
    """Remplace le client (tests, mode démo) ; None revient au vrai client."""
    global _client
    _client = client


def to_dicts(content: list) -> list[dict]:
    """Blocs de réponse -> dictionnaires stockables ; les autres types sont ignorés."""
    result = []
    for block in content:
        if block.type == "text":
            result.append({"type": "text", "text": block.text})
        elif block.type == "tool_use":
            result.append({"type": "tool_use", "id": block.id, "name": block.name, "input": block.input})
    return result


def with_cache(messages: list[dict]) -> list[dict]:
    """Copie de l'historique dont le dernier bloc porte le point de cache."""
    result = copy.deepcopy(messages)
    if not result:
        return result
    last = result[-1]
    if isinstance(last["content"], str):
        last["content"] = [{"type": "text", "text": last["content"]}]
    last["content"][-1]["cache_control"] = {"type": "ephemeral"}
    return result


def system_block(text: str) -> list[dict]:
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


def add_usage(session: dict, usage: Any) -> None:
    """Cumule les tokens d'un appel ; un champ absent ou None vaut 0."""
    totals = session["usage"]
    for key in (
        "input_tokens",
        "output_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
    ):
        totals[key] = totals.get(key, 0) + (getattr(usage, key, None) or 0)


def cost_usd(usage: dict) -> float | None:
    """Coût estimé, ou None si les tarifs ne sont pas tous renseignés."""
    prices = config.prices()
    if prices is None:
        return None
    total = (
        usage.get("input_tokens", 0) * prices["input"]
        + usage.get("output_tokens", 0) * prices["output"]
        + usage.get("cache_read_input_tokens", 0) * prices["cache_read"]
        + usage.get("cache_creation_input_tokens", 0) * prices["cache_write"]
    )
    return round(total / 1_000_000, 2)


def user_message(exc: Exception, model_var: str) -> str:
    """Message affiché à l'utilisateur pour une erreur d'appel."""
    if isinstance(exc, anthropic.AuthenticationError):
        return "Clé API Anthropic invalide : vérifiez ANTHROPIC_API_KEY."
    if isinstance(exc, anthropic.NotFoundError):
        return f"Modèle introuvable : vérifiez {model_var}."
    # L'API n'a pas de type d'erreur propre à ce cas (400 ou 429) : seul son texte le distingue.
    if any(text in str(exc) for text in ("API usage limits", "credit balance is too low")):
        return (
            "Limite de dépenses atteinte ou crédit épuisé sur le compte Anthropic : "
            "vérifiez la facturation dans la Console Anthropic."
        )
    overloaded = isinstance(exc, anthropic.APIStatusError) and exc.status_code == 529
    if isinstance(exc, anthropic.RateLimitError) or overloaded:
        return "L'API Anthropic est saturée, réessayez dans un instant."
    return "Erreur pendant la réponse. Réessayez."


async def stream_message(
    model: str,
    max_tokens: int,
    system: list[dict],
    messages: list[dict],
    tools: list[dict],
    on_text: Callable[[str], None] | None = None,
    on_tool_input: Callable[[str, str, dict], None] | None = None,
    tool_choice: dict | None = None,
) -> Any:
    """Seule fonction qui appelle le modèle ; renvoie le message final.

    `on_tool_input(étape, outil, entrée partielle)` suit l'écriture des appels d'outils :
    « start » à l'ouverture du bloc, « delta » à chaque morceau (entrée analysée jusque-là),
    « stop » à sa fermeture. `tool_choice` n'est transmis que s'il est donné.
    """
    extra = {"tool_choice": tool_choice} if tool_choice else {}
    async with get_client().messages.stream(
        model=model, max_tokens=max_tokens, system=system, messages=messages, tools=tools, **extra
    ) as stream:
        tool_name = None
        async for event in stream:
            kind = getattr(event, "type", None)
            if kind == "text":
                if on_text:
                    on_text(event.text)
            elif on_tool_input is None:
                continue
            elif kind == "content_block_start" and event.content_block.type == "tool_use":
                tool_name = event.content_block.name
                on_tool_input("start", tool_name, {})
            elif kind == "input_json" and tool_name:
                snapshot = event.snapshot
                on_tool_input("delta", tool_name, snapshot if isinstance(snapshot, dict) else {})
            elif kind == "content_block_stop" and tool_name:
                on_tool_input("stop", tool_name, {})
                tool_name = None
        return await stream.get_final_message()


async def check_models() -> bool:
    """Vrai si les trois modèles configurés sont accessibles."""
    ok = True
    for model in (config.MODEL_DISCOVERY, config.MODEL_BUILD, config.MODEL_REVIEW):
        try:
            await get_client().models.retrieve(model)
        except Exception as exc:
            log(logger, "models.check_failed", level=logging.WARNING, model=model, error=type(exc).__name__)
            ok = False
    return ok
