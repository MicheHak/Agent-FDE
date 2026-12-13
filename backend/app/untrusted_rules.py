"""Règles V18 à V22 : dossiers dont l'agent exécute du code ou lit du contenu non fiable.

Heuristiques volontairement prudentes : dans le doute, aucune alerte. Un dossier qui
n'exécute pas de code n'est jamais signalé.
"""

import ast
import re

import yaml

Files = dict[str, str | None]

COMPOSE = "docker-compose.yml"
HARDENED_LEVELS = ("equipe", "production")
_CODE_SUFFIXES = (".py", ".sh", ".js", ".ts", ".mjs")
# Un processus lancé (sous-processus) ...
_SPAWN = re.compile(
    r"subprocess\.|create_subprocess|Popen\(|os\.system\(|child_process|\bexecFile?\(|\bspawn\("
)
# ... qui exécute un sous-agent de code ou des commandes du dépôt cible.
_TARGET_COMMAND = re.compile(
    r"claude-code|[\"']claude[\"']|\bclaude -p\b"
    r"|git (?:clone|checkout|push|apply)|[\"']git[\"']"
    r"|npm (?:ci|install|test|run)|[\"']npm[\"']|pnpm|yarn|pytest|cargo test|go test"
)
# L'usage du SDK de sous-agent suffit : il lance lui-même les processus.
_SUBAGENT_SDK = re.compile(
    r"^\s*(?:from|import)\s+claude_(?:agent|code)_sdk\b|\bClaudeSDKClient\b"
    r"|(?:from|require\()\s*[\"']@anthropic-ai/claude-(?:agent-sdk|code)[\"']",
    re.M,
)
# Signal fort : un sous-agent, ou du code venu d'ailleurs (dépôt cloné, patch appliqué).
_UNTRUSTED_COMMAND = re.compile(
    r"\bclaude\s+(?:-p|--print|--dangerously-skip-permissions)\b|[\"']claude[\"']"
    r"|\bgit\s+(?:clone|apply)\b|[\"']git[\"'],\s*[\"'](?:clone|apply)[\"']"
)
_SHELL_COMMENT = re.compile(r"^\s*#.*$", re.M)
_EXEC_SERVICE_NAME = re.compile(
    r"sandbox|runner|executor|sous-?agent|subagent|jail|claude|code-?worker", re.I
)
_SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL|PASSWD", re.I)
_INTEGRATION_TEST = re.compile(
    r"(?:^|/)(?:test_?)?\w*(?:isolation|sandbox|integration|container|conteneur)\w*\.(?:py|sh)$", re.I
)
_THREAT_DOC = re.compile(r"^docs/[^/]*(?:menace|threat|securite|sécurité|security)[^/]*\.md$", re.I)
_FROM = re.compile(r"^\s*FROM\s+(?:--platform=\S+\s+)?(\S+)(?:\s+AS\s+(\S+))?", re.I | re.M)
_RE_CALL = re.compile(r"^(?:re\.)?(?:compile|search|match|fullmatch|findall|finditer|sub|subn|split)$")
_MODEL_HINT = re.compile(r"anthropic|claude|llm|completion|model_output|\.content\b", re.I)
# Quantificateur imbriqué : un groupe qui finit par + ou * et est lui-même répété.
_NESTED_QUANTIFIER = re.compile(r"\((?:[^()\\]|\\.)*[+*]\??\)(?:[+*]|\{\d+,\d*\})")
# Un élément de regex (échappement, classe ou caractère) et son quantificateur éventuel.
_ATOM = re.compile(r"(\\.|\[\^?\]?(?:\\.|[^\]\\])*\]|.)((?:[+*?]|\{\d*,?\d*\})\??)?", re.S)


def _readable(files: Files, suffix: str | tuple[str, ...] = "") -> list[tuple[str, str]]:
    return [(p, t) for p, t in files.items() if t is not None and p.endswith(suffix)]


def _runs_untrusted_code(path: str, text: str) -> bool:
    if path.endswith(".sh"):
        # Un script shell lance ses commandes directement : pas de motif de sous-processus.
        return bool(_UNTRUSTED_COMMAND.search(_SHELL_COMMENT.sub("", text)))
    if _SUBAGENT_SDK.search(text):
        return True
    # Sous scripts/ (outils de développement), lancer les tests du dossier ne compte pas.
    command = _UNTRUSTED_COMMAND if path.startswith("scripts/") else _TARGET_COMMAND
    return bool(_SPAWN.search(text) and command.search(text))


def executes_code(files: Files) -> bool:
    """Vrai si un fichier de code pilote un sous-agent ou exécute des commandes du dépôt cible."""
    return any(
        _runs_untrusted_code(path, text)
        for path, text in _readable(files, _CODE_SUFFIXES)
        if not path.startswith(("tests/", "evals/"))
    )


def _services(files: Files) -> dict[str, dict]:
    text = files.get(COMPOSE)
    if text is None:
        return {}
    try:
        data = yaml.safe_load(text)
    except (yaml.YAMLError, ValueError, RecursionError):
        return {}
    services = data.get("services") if isinstance(data, dict) else None
    if not isinstance(services, dict):
        return {}
    return {str(n): s for n, s in services.items() if isinstance(s, dict)}


def code_services(files: Files) -> list[str]:
    """Services qui exécutent du code : par leur nom, sinon tous ceux qui sont construits."""
    if not executes_code(files):
        return []
    services = _services(files)
    named = [n for n in services if _EXEC_SERVICE_NAME.search(n)]
    return named or [n for n, s in services.items() if "build" in s]


def _mapping(value: object, key: str) -> dict:
    """Sous-objet `key` d'un objet YAML ; vide si l'un des deux n'est pas un objet."""
    child = value.get(key) if isinstance(value, dict) else None
    return child if isinstance(child, dict) else {}


def _limit(service: dict, direct: str, deploy: str) -> bool:
    if service.get(direct):
        return True
    limits = _mapping(_mapping(_mapping(service, "deploy"), "resources"), "limits")
    return bool(limits.get(deploy))


def v18_resource_limits(files: Files, level: str) -> list[str]:
    if level not in HARDENED_LEVELS:
        return []
    services = _services(files)
    errors = []
    for name in code_services(files):
        for label, direct, deploy in (
            ("mem_limit", "mem_limit", "memory"),
            ("pids_limit", "pids_limit", "pids"),
        ):
            if not _limit(services[name], direct, deploy):
                errors.append(
                    f"{COMPOSE}, service {name} : limite manquante ({label}) pour un service qui "
                    f"exécute du code (niveau {level})"
                )
    return errors


def _env_names(service: dict) -> list[str]:
    env = service.get("environment")
    if isinstance(env, dict):
        return [str(k) for k in env]
    if isinstance(env, list):
        return [str(e).split("=", 1)[0] for e in env]
    return []


def v19_sandbox_secrets(files: Files, level: str) -> list[str]:
    """Pas d'`env_file` ni de variable secrète vers un service bac à sable (par son nom)."""
    if level not in HARDENED_LEVELS:
        return []
    services, errors = _services(files), []
    for name in code_services(files):
        if not _EXEC_SERVICE_NAME.search(name):
            continue  # service principal : rattaché au bac à sable par le nom seulement
        service = services[name]
        if service.get("env_file"):
            errors.append(
                f"{COMPOSE}, service {name} : `env_file` vers un service qui exécute du code non fiable : "
                "passe les secrets nécessaires par fichiers montés (secrets), jamais par l'environnement"
            )
        errors += [
            f"{COMPOSE}, service {name} : la variable {var} (secret) est exposée à un service qui "
            "exécute du code non fiable : retire-la (relais d'authentification côté serveur)"
            for var in _env_names(service)
            if _SECRET_NAME.search(var)
        ]
    return errors


def _base_images(files: Files) -> list[tuple[str, str]]:
    images = []
    for path, text in _readable(files):
        if path.rsplit("/", 1)[-1].startswith("Dockerfile"):
            stages = {m.group(2).lower() for m in _FROM.finditer(text) if m.group(2)}
            images += [
                (path, m.group(1))
                for m in _FROM.finditer(text)
                if m.group(1).lower() not in stages
                and m.group(1).lower() != "scratch"
                and "$" not in m.group(1)
            ]
    pulled = [s for s in _services(files).values() if s.get("image") and "build" not in s]
    images += [(COMPOSE, str(s["image"])) for s in pulled]
    return images


def v20_pinned_images(files: Files, level: str) -> list[str]:
    if level != "production":
        return []
    return [
        f"{path} : image de base `{image}` non épinglée par digest (@sha256:…) pour le niveau production"
        for path, image in _base_images(files)
        if "@sha256:" not in image and "$" not in image
    ]


def _is_integration_test(path: str) -> bool:
    """Script de tests d'intégration : tout script sous tests/integration/, ou nommé comme tel."""
    if path.startswith("tests/integration/") and path.endswith((".py", ".sh")):
        return True
    return path.startswith(("tests/", "scripts/")) and bool(_INTEGRATION_TEST.search(path))


def v21_isolation_proofs(files: Files, level: str) -> list[str]:
    if level not in HARDENED_LEVELS or not executes_code(files):
        return []
    errors = []
    if not any(_is_integration_test(p) for p in files):
        errors.append(
            "Le dossier exécute du code non fiable mais aucun script de tests d'intégration en conteneur "
            "n'existe (ex. tests/integration/test_isolation.py ou scripts/test_isolation.sh) : "
            "prouve réellement l'isolement, sans mock d'uid ni de Popen"
        )
    if not any(_THREAT_DOC.match(p) for p in files):
        errors.append(
            "Le dossier exécute du code non fiable mais aucune analyse des menaces n'existe "
            "(ex. docs/10-analyse-des-menaces.md : menaces, mesures, risques résiduels)"
        )
    return errors


def _re_patterns(tree: ast.AST) -> list[tuple[int, str]]:
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        func = ast.unparse(node.func)
        arg = node.args[0]
        if _RE_CALL.match(func) and isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            found.append((node.lineno, arg.value))
    return found


# Échappements alphanumériques qui désignent un seul caractère littéral.
_LITERAL_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "f": "\f", "v": "\v"}


def _has_separator(group: str) -> bool:
    """Vrai si le groupe répété impose un littéral qu'aucun de ses éléments quantifiés ne consomme.

    Ce séparateur fixe la frontière entre deux répétitions : pas d'explosion (`(?:-[a-z]+)*`).
    """
    body = re.sub(r"^\?(?::|P<\w+>)", "", group[1 : group.rfind(")")])
    literals, quantified = [], []
    for atom, quantifier in _ATOM.findall(body):
        if atom == "|":
            return False  # alternative : aucun littéral n'est obligatoire
        if quantifier:
            quantified.append(atom)
        elif len(atom) == 1 and atom not in ".^$":
            literals.append(atom)
        elif len(atom) == 2 and atom[0] == "\\":
            if atom[1] in _LITERAL_ESCAPES:
                literals.append(_LITERAL_ESCAPES[atom[1]])
            elif not atom[1].isalnum():
                literals.append(atom[1])
    try:
        return any(not any(re.fullmatch(q, c, re.S) for q in quantified) for c in literals)
    except re.error:
        return False


def _exponential(pattern: str) -> bool:
    return any(not _has_separator(m.group(0)) for m in _NESTED_QUANTIFIER.finditer(pattern))


def v22_redos(files: Files, level: str) -> list[str]:
    """Quantificateurs imbriqués (`(a+)+`) dans un fichier Python qui traite des sorties de modèle."""
    errors = []
    for path, text in _readable(files, ".py"):
        if not _MODEL_HINT.search(text):
            continue
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError):
            continue
        errors += [
            f"{path} ligne {line} : motif de regex à quantificateurs imbriqués ({pattern[:60]}) "
            "exponentiel sur une sortie de modèle (ReDoS) : réécris-le sans retour arrière "
            "(découpage de chaîne, analyseur) et borne la taille de l'entrée"
            for line, pattern in _re_patterns(tree)
            if _exponential(pattern)
        ]
    return errors
