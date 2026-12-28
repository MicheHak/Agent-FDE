"""Blueprints par niveau (resources/blueprints.json) et validateur du dossier généré."""

import ast
import json
import re
from functools import cache
from pathlib import Path

import yaml

from app import untrusted_rules

_RESOURCE = Path(__file__).parent / "resources" / "blueprints.json"

PROCESS_DOC = "docs/02-process-mapping.md"
ARCHI_DOC = "docs/03-architecture.md"
COMPOSE = "docker-compose.yml"
ENV_EXAMPLE = ".env.example"

_SECRETS = re.compile(
    # Préfixe coupé en deux : le grep de clés de l'étape 13 ne doit rien trouver ici.
    r"sk-"
    r"ant-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}|ghp_[A-Za-z0-9]{30,}"
)
_DECLARED = re.compile(r"^\s*#?\s*([A-Z][A-Z0-9_]*)=", re.MULTILINE)
_COMPOSE_VAR = re.compile(r"\$\{([A-Z][A-Z0-9_]*)")
_PYTHON_VAR = re.compile(r"""os\.(?:getenv\(|environ\.get\(|environ\[)\s*["']([A-Z][A-Z0-9_]*)["']""")
_IGNORED_VARS = {"PATH", "HOME", "PWD", "USER", "TZ", "HOSTNAME", "PYTHONPATH", "PORT"}
_MERMAID_TYPES = (
    "flowchart",
    "graph",
    "sequenceDiagram",
    "stateDiagram",
    "erDiagram",
    "classDiagram",
    "gantt",
    "journey",
    "pie",
    "mindmap",
    "timeline",
)

# Contenu des fichiers du dossier : chemin relatif -> texte, None si illisible en UTF-8.
Files = dict[str, str | None]


@cache
def load() -> dict:
    return json.loads(_RESOURCE.read_text(encoding="utf-8"))


def _chain(level: str) -> list[dict]:
    """Niveaux hérités, du plus général (poc) au niveau demandé."""
    levels = load()["levels"]
    chain = [levels[level]]
    while parent := chain[0].get("extends"):
        chain.insert(0, levels[parent])
    return chain


def required_files(level: str) -> list[str]:
    return list(dict.fromkeys(f["path"] for block in _chain(level) for f in block["files"]))


def expected_files(level: str) -> int:
    """Nombre de fichiers attendus (estimation de progression), jamais sous les obligatoires."""
    configured = load()["levels"][level].get("expected_files", 0)
    return max(configured, len(required_files(level)))


def limits(level: str) -> dict[str, int]:
    block = load()["levels"][level]
    return {key: block[key] for key in ("min_eval_cases", "min_redteam_cases")}


def render(level: str) -> str:
    """Blueprint en Markdown, ajouté au prompt système de construction."""
    minimums = limits(level)
    footer = [f"Minimum de cas dans evals/dataset.jsonl : {minimums['min_eval_cases']}."]
    if minimums["min_redteam_cases"] > 0:
        footer.append(f"Minimum de cas dans evals/redteam.jsonl : {minimums['min_redteam_cases']}.")
    blocks = []
    for block in _chain(level):
        files = [f"- `{f['path']}` — {f['description']}" for f in block["files"]]
        header = [f"### Fichiers obligatoires — niveau {block['label']}", ""]
        blocks.append("\n".join([*header, *files, "", *footer]))
    return "\n\n".join(blocks)


def _read_files(output_dir: Path) -> tuple[Files, Files]:
    """Textes stricts (None si illisible) et textes tolérants (pour la recherche de secrets)."""
    strict: Files = {}
    lenient: Files = {}
    for path in sorted(output_dir.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(output_dir).as_posix()
        data = path.read_bytes()
        lenient[rel] = data.decode("utf-8", errors="replace")
        try:
            strict[rel] = data.decode("utf-8")
        except UnicodeDecodeError:
            strict[rel] = None
    return strict, lenient


def _readable(files: Files, suffix: str = "") -> list[tuple[str, str]]:
    return [(p, t) for p, t in files.items() if t is not None and p.endswith(suffix)]


def _check_unreadable(files: Files) -> list[str]:
    return [f"{p} : fichier non lisible en UTF-8" for p, t in files.items() if t is None]


def _v1_required(files: Files, level: str) -> list[str]:
    return [
        f"Fichier obligatoire manquant ou vide : {path}"
        for path in required_files(level)
        if path not in files or (files[path] is not None and not files[path].strip())
    ]


def _mermaid_spans(text: str) -> list[tuple[list[str], list[str]]]:
    """Chaque bloc Mermaid, avec les lignes qui le suivent jusqu'au bloc de code suivant."""
    spans: list[tuple[list[str], list[str]]] = []
    current: list[str] | None = None
    after: list[str] | None = None  # lignes qui suivent le dernier bloc, None après un autre bloc de code
    for line in text.split("\n"):
        if current is None:
            if line.strip() == "```mermaid":
                current = []
            elif line.strip().startswith("```"):
                after = None
            elif after is not None:
                after.append(line)
        elif line.strip() == "```":
            after = []
            spans.append((current, after))
            current = None
        else:
            current.append(line)
    return spans


def _mermaid_blocks(text: str) -> list[list[str]]:
    return [block for block, _ in _mermaid_spans(text)]


def _first_line(block: list[str]) -> str:
    return next((line.strip() for line in block if line.strip()), "")


def _v2_process(files: Files, level: str) -> list[str]:
    text = files.get(PROCESS_DOC)
    if text is None or len(_mermaid_blocks(text)) >= 2:
        return []
    return [f"{PROCESS_DOC} doit contenir les diagrammes as-is et to-be en Mermaid"]


def _v3_architecture(files: Files, level: str) -> list[str]:
    text = files.get(ARCHI_DOC)
    if text is None:
        return []
    blocks = _mermaid_blocks(text)
    if len(blocks) >= 2 and any(_first_line(b) == "sequenceDiagram" for b in blocks):
        return []
    return [f"{ARCHI_DOC} doit contenir un schéma d'architecture et un diagramme de séquence"]


def _v4_api_key(files: Files, level: str) -> list[str]:
    text = files.get(ENV_EXAMPLE)
    if text is None or any(line.startswith("ANTHROPIC_API_KEY=") for line in text.split("\n")):
        return []
    return [f"{ENV_EXAMPLE} doit déclarer ANTHROPIC_API_KEY"]


def _v5_secrets(files: Files, level: str) -> list[str]:
    return [
        f"Secret probable dans {path} : remplace-le par une variable d'environnement"
        for path, text in _readable(files)
        if _SECRETS.search(text)
    ]


def _v6_env_files(files: Files, level: str) -> list[str]:
    errors = []
    for path in files:
        name = path.rsplit("/", 1)[-1]
        if name == ".env" or (name.startswith(".env.") and name != ENV_EXAMPLE):
            errors.append(f"Le dossier ne doit pas contenir de fichier {path}")
    return errors


def _check_cases(path: str, text: str, minimum: int, level: str) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    count = 0
    for number, line in enumerate(text.split("\n"), start=1):
        if not line.strip():
            continue
        count += 1
        try:
            case = json.loads(line)
        except (ValueError, RecursionError):
            case = None
        if not isinstance(case, dict):
            errors.append(f"{path} ligne {number} : JSON invalide")
            continue
        errors += [
            f"{path} ligne {number} : champ {field} manquant"
            for field in ("id", "input", "expected_behavior")
            if field not in case
        ]
        if "id" in case:
            key = json.dumps(case["id"], sort_keys=True)
            if key in seen:
                errors.append(f"{path} : identifiant en double ({case['id']})")
            seen.add(key)
    if count < minimum:
        errors.append(f"{path} : {count} cas, minimum {minimum} pour le niveau {level}")
    return errors


def _v7_eval_cases(files: Files, level: str) -> list[str]:
    minimums = limits(level)
    errors: list[str] = []
    for path, key in (
        ("evals/dataset.jsonl", "min_eval_cases"),
        ("evals/redteam.jsonl", "min_redteam_cases"),
    ):
        text = files.get(path)
        if text is not None and minimums[key] > 0:
            errors += _check_cases(path, text, minimums[key], level)
    return errors


def _v8_python(files: Files, level: str) -> list[str]:
    errors = []
    for path, text in _readable(files, ".py"):
        try:
            ast.parse(text)
        except SyntaxError as exc:
            errors.append(f"Erreur de syntaxe Python dans {path} ligne {exc.lineno or 1} : {exc.msg}")
        except (ValueError, RecursionError, MemoryError) as exc:
            errors.append(f"Erreur de syntaxe Python dans {path} ligne 1 : {type(exc).__name__}")
    return errors


def _check_yaml(path: str, text: str) -> list[str]:
    try:
        data = yaml.safe_load(text)
    except (yaml.YAMLError, ValueError, RecursionError) as exc:
        problem = getattr(exc, "problem", None) or type(exc).__name__
        return [f"{path} : YAML invalide ({problem})"]
    if path == COMPOSE and not (isinstance(data, dict) and data.get("services")):
        return [f"{COMPOSE} doit définir au moins un service"]
    return []


def _v9_data_files(files: Files, level: str) -> list[str]:
    errors: list[str] = []
    for path, text in _readable(files):
        if path.endswith((".yml", ".yaml")):
            errors += _check_yaml(path, text)
        elif path.endswith(".json"):
            try:
                json.loads(text)
            except (ValueError, RecursionError) as exc:
                errors.append(f"{path} : JSON invalide ({exc})")
    return errors


def _v10_variables(files: Files, level: str) -> list[str]:
    declared = set(_DECLARED.findall(files.get(ENV_EXAMPLE) or "")) | _IGNORED_VARS
    errors = []
    for path, text in _readable(files):
        if path == COMPOSE:
            used = _COMPOSE_VAR.findall(text)
        elif path.endswith(".py"):
            used = _PYTHON_VAR.findall(text)
        else:
            continue
        errors += [
            f"Variable {name} utilisée dans {path} mais absente de {ENV_EXAMPLE}"
            for name in dict.fromkeys(used)
            if name not in declared
        ]
    return errors


def _is_incomplete(line: str) -> bool:
    stripped = line.strip()
    return (
        "TODO" in line
        or "FIXME" in line
        or stripped == "..."
        or stripped.startswith("raise NotImplementedError")
    )


def _v11_complete_code(files: Files, level: str) -> list[str]:
    return [
        f"Code incomplet dans {path} ligne {number}"
        for path, text in _readable(files, ".py")
        if path.startswith("app/")
        for number, line in enumerate(text.split("\n"), start=1)
        if _is_incomplete(line)
    ]


def _v12_readme(files: Files, level: str) -> list[str]:
    text = files.get("README.md")
    if text is None or "docker compose" in text:
        return []
    return ["README.md doit expliquer le déploiement avec docker compose"]


def _mermaid_problems(block: list[str]) -> list[str]:
    first = _first_line(block)
    if not first:
        return ["diagramme vide"]
    if not first.startswith(_MERMAID_TYPES):
        return [f"type de diagramme inconnu ({first[:30]})"]
    is_flowchart = first.startswith(("flowchart", "graph"))
    problems = []
    if is_flowchart:
        opened = sum(line.strip().startswith("subgraph") for line in block)
        if opened != sum(line.strip() == "end" for line in block):
            problems.append("subgraph non fermé")
    for number, line in enumerate(block, start=1):
        if line.count('"') % 2:
            problems.append(f"guillemets non fermés ligne {number}")
        elif is_flowchart:
            bare = re.sub(r'"[^"]*"', "", line)
            if any(bare.count(a) != bare.count(b) for a, b in ("[]", "()", "{}")):
                problems.append(f"crochets ou parenthèses non fermés ligne {number}")
    return problems


def _v13_mermaid(files: Files, level: str) -> list[str]:
    return [
        f"{path}, diagramme {index} : {problem}"
        for path, text in _readable(files, ".md")
        for index, block in enumerate(_mermaid_blocks(text), start=1)
        for problem in _mermaid_problems(block)
    ]


_STYLED_DOCS = (PROCESS_DOC, ARCHI_DOC)
_GRAMMAR = (
    *("start", "finish", "human", "agent", "service", "decision"),
    *("approval", "db", "doc", "ext", "io", "wait", "guard", "check"),
)
_STYLE_USE = re.compile(r":::\s*([A-Za-z_][\w-]*)")
_CLASS_LINE = re.compile(r"^\s*class\s+[\w,\s]+?\s+([A-Za-z_][\w-]*)\s*;?\s*$")
_CLASS_DEF = re.compile(r"^\s*classDef\s+([\w,-]+)")
_ZOOM = re.compile(r"^\s*%%\s*zoom:\s*([A-Za-z_]\w*)\s*$")
_IDENT = re.compile(r"[A-Za-z_]\w*")


def _is_flowchart(block: list[str]) -> bool:
    return _first_line(block).startswith(("flowchart", "graph"))


def _code_lines(block: list[str]) -> list[str]:
    """Lignes hors commentaires, libellés entre guillemets retirés."""
    return [re.sub(r'"[^"]*"', "", line) for line in block if not line.strip().startswith("%%")]


def _zoom_target(block: list[str]) -> str | None:
    return next((m.group(1) for line in block if (m := _ZOOM.match(line))), None)


def _used_styles(lines: list[str]) -> set[str]:
    used = {m for line in lines for m in _STYLE_USE.findall(line)}
    return used | {m.group(1) for line in lines if (m := _CLASS_LINE.match(line))}


def _style_problems(block: list[str], after: list[str]) -> list[str]:
    lines = _code_lines(block)
    used = _used_styles(lines)
    if not used:
        return ["aucune forme de la grammaire (:::agent, :::db…)"]
    defined = {name for line in lines if (m := _CLASS_DEF.match(line)) for name in m.group(1).split(",")}
    problems = [f"style inconnu ({name})" for name in sorted(used - set(_GRAMMAR) - defined)]
    missing = sorted((used & set(_GRAMMAR)) - defined)
    if missing:
        problems.append(f"couleurs manquantes (classDef {', '.join(missing)})")
    head = [line.strip().lstrip("*_ ") for line in after if line.strip()][:2]
    if not any(line.startswith("Légende") for line in head):
        problems.append("légende manquante sous le diagramme")
    return problems


def _zoom_problems(blocks: list[list[str]]) -> dict[int, str]:
    """Index du bloc → problème, pour chaque zoom sans forme correspondante."""
    problems: dict[int, str] = {}
    parent: set[str] | None = None
    for index, block in enumerate(blocks):
        target = _zoom_target(block)
        if target is None:
            ids = {word for line in _code_lines(block) for word in _IDENT.findall(line)}
            parent = ids if _is_flowchart(block) else None
        elif not _is_flowchart(block):
            problems[index] = "un zoom doit être un flowchart"
        elif parent is None or target not in parent:
            problems[index] = f"zoom vers une forme absente ({target})"
    return problems


def _v17_diagram_grammar(files: Files, level: str) -> list[str]:
    errors = []
    for path, text in _readable(files, ".md"):
        spans = _mermaid_spans(text)
        zooms = _zoom_problems([block for block, _ in spans])
        for index, (block, after) in enumerate(spans):
            problems = [zooms[index]] if index in zooms else []
            if path in _STYLED_DOCS and _is_flowchart(block):
                problems += _style_problems(block, after)
            errors += [f"{path}, diagramme {index + 1} : {problem}" for problem in problems]
    return errors


_HEADING = re.compile(r"^#{2,4}\s+(.+)$", re.MULTILINE)
# Sections de conception attendues dans docs/03 : (motif du titre, nom affiché, niveaux).
_DESIGN_SECTIONS = (
    (r"mod[eè]le de donn[ée]es", "Modèle de données", ("poc", "equipe", "production")),
    (r"interfaces", "Interfaces", ("poc", "equipe", "production")),
    (r"d[ée]cisions", "Décisions", ("poc", "equipe", "production")),
    (r"exigences non fonctionnelles", "Exigences non fonctionnelles", ("equipe", "production")),
    (r"pannes", "Dimensionnement et pannes", ("equipe", "production")),
    (r"dimensionnement", "Dimensionnement et pannes", ("production",)),
)


def _v23_system_design(files: Files, level: str) -> list[str]:
    text = files.get(ARCHI_DOC)
    if text is None:
        return []
    headings = " | ".join(h.lower() for h in _HEADING.findall(text))
    missing = [
        name
        for pattern, name, levels in _DESIGN_SECTIONS
        if level in levels and not re.search(pattern, headings)
    ]
    if not missing:
        return []
    names = ", ".join(f"« {name} »" for name in dict.fromkeys(missing))
    return [f"{ARCHI_DOC} : section de conception manquante ({names}), voir « Conception du système »"]


GUARDRAILS = "app/guardrails.py"
OUTPUT_CHECK = "validate_output"


def _defines_output_check(tree: ast.Module) -> bool:
    return any(
        isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == OUTPUT_CHECK
        for node in ast.walk(tree)
    )


def _uses_output_check(tree: ast.Module) -> bool:
    """Appel direct, ou fonction passée en argument, sous son nom ou un alias d'import."""
    nodes = list(ast.walk(tree))
    names = {OUTPUT_CHECK} | {
        alias.asname
        for node in nodes
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
        if alias.name == OUTPUT_CHECK and alias.asname
    }
    return any(
        (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in names)
        or (isinstance(node, ast.Attribute) and node.attr == OUTPUT_CHECK)
        for node in nodes
    )


def _v24_output_check(files: Files, level: str) -> list[str]:
    """Contrôle de sortie défini dans les garde-fous et utilisé ailleurs dans app/."""
    unreadable = any(t is None for p, t in files.items() if p.startswith("app/") and p.endswith(".py"))
    if GUARDRAILS not in files or unreadable:
        return []
    try:
        trees = {p: ast.parse(t) for p, t in _readable(files, ".py") if p.startswith("app/")}
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []  # déjà signalé par V8 ; l'appel peut se trouver dans le fichier illisible
    if not _defines_output_check(trees.pop(GUARDRAILS)):
        return [
            f"{GUARDRAILS} doit définir la fonction `{OUTPUT_CHECK}` (def) : "
            "contrôle de la réponse de l'agent avant qu'elle parte"
        ]
    if not any(_uses_output_check(tree) for tree in trees.values()):
        return [
            f"`{OUTPUT_CHECK}` ({GUARDRAILS}) n'est utilisée par aucun autre fichier de app/ : appelle-la "
            "directement dans le fichier qui reçoit la réponse du modèle (par ex. app/agent.py), "
            "avant qu'elle parte"
        ]
    return []


def _v25_controls_in_diagram(files: Files, level: str) -> list[str]:
    """Présence des deux contrôles ; leur position dans le parcours n'est pas vérifiée."""
    text = files.get(ARCHI_DOC)
    if text is None:
        return []
    used: set[str] = set()
    for block in _mermaid_blocks(text):
        if _is_flowchart(block) and _zoom_target(block) is None:
            used |= _used_styles(_code_lines(block))
    return [
        f"{ARCHI_DOC} : le schéma d'architecture ne montre pas le {name} (:::{style}, hors zooms)"
        for style, name in (("guard", "garde-fou d'entrée"), ("check", "contrôle de sortie"))
        if style not in used
    ]


_HARDENED_LEVELS = ("equipe", "production")
RUNBOOK = "docs/08-runbook.md"
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_SNAKE_EVENT = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)+")
_DOTTED_EVENT = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+")
_FILE_SUFFIXES = {
    "py",
    "md",
    "json",
    "jsonl",
    "yml",
    "yaml",
    "log",
    "env",
    "txt",
    "sh",
    "db",
    "sqlite",
    "toml",
    "cfg",
    "ini",
    "html",
    "js",
    "css",
    "lock",
    "example",
    "conf",
    "csv",
    "sql",
}
_RISKY_TOOLS = re.compile(
    r"Bash\(cat:\*\)|Bash\((?:curl|wget|nc|ssh|npx?|node|npm|pnpm|yarn):\*\)|\bWebFetch\b|\bWebSearch\b"
)


def _hardening_gaps(service: object) -> list[str]:
    if not isinstance(service, dict):
        return []
    gaps = []
    if "ALL" not in [str(c).upper() for c in service.get("cap_drop") or []]:
        gaps.append("cap_drop: [ALL]")
    options = [str(o).replace(" ", "") for o in service.get("security_opt") or []]
    accepted = ("no-new-privileges:true", "no-new-privileges=true", "no-new-privileges")
    if not any(o in accepted for o in options):
        gaps.append("security_opt: [no-new-privileges:true]")
    if service.get("read_only") is not True:
        gaps.append("read_only: true")
    return gaps


def _v14_compose_hardened(files: Files, level: str) -> list[str]:
    text = files.get(COMPOSE)
    if level not in _HARDENED_LEVELS or text is None:
        return []
    try:
        data = yaml.safe_load(text)
    except (yaml.YAMLError, ValueError, RecursionError):
        return []
    services = data.get("services") if isinstance(data, dict) else None
    if not isinstance(services, dict):
        return []
    return [
        f"{COMPOSE}, service {name} : durcissement manquant ({gap}) pour le niveau {level}"
        for name, service in services.items()
        for gap in _hardening_gaps(service)
    ]


def _event_candidates(runbook: str) -> list[str]:
    found = []
    for token in (t.strip() for t in _INLINE_CODE.findall(runbook)):
        if _SNAKE_EVENT.fullmatch(token):
            found.append(token)
        elif _DOTTED_EVENT.fullmatch(token) and token.rsplit(".", 1)[-1] not in _FILE_SUFFIXES:
            found.append(token)
    return list(dict.fromkeys(found))


def _v15_runbook_events(files: Files, level: str) -> list[str]:
    runbook = files.get(RUNBOOK)
    code = "\n".join(t for p, t in _readable(files, ".py") if p.startswith("app/"))
    if runbook is None or not code:
        return []
    return [
        f"{RUNBOOK} cite l'événement `{event}` qui n'existe dans aucun fichier de app/ : "
        "aligne le runbook sur le code (ou ajoute l'événement au code)"
        for event in _event_candidates(runbook)
        if event not in code
    ]


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


_ALLOW_KEY = re.compile(
    r"(?<![A-Za-z])(?:allow\w*[\"']?\s*[=:]|tools[\"']?\s*[=:]|--allowed-?tools\b\s*=?)",
    re.IGNORECASE,
)
_DENY_KEY = re.compile(r"(?:disallow|deny|denied|block|forbid)\w*[\"']?\s*[=:]?", re.IGNORECASE)


def _span_continues(rest: str, depth: int, yaml_indent: int | None) -> tuple[int, bool]:
    """Profondeur de crochets après `rest` (valeur de la clé seule) ; True si la liste continue."""
    opened = sum(rest.count(c) for c in "[({")
    closed = sum(rest.count(c) for c in "])}")
    depth = max(0, depth + opened - closed)
    return depth, yaml_indent is not None or depth > 0 or rest.rstrip().endswith("\\")


def _v16_risky_tools(files: Files, level: str) -> list[str]:
    """Outils à risque dans une liste d'outils AUTORISÉS (interdits, assertions, docs ignorés).

    Chaque ligne est rattachée à la liste (clé + crochets/antislash/YAML) qui la contient ;
    sans rattachement à une clé d'outils autorisés, rien n'est signalé.
    """
    errors = []
    for path, text in _readable(files):
        if path.endswith(".md"):
            continue
        kind, depth, yaml_indent = None, 0, None
        for number, line in enumerate(text.split("\n"), start=1):
            if kind and yaml_indent is not None:
                item = line.strip()
                if item and not (_indent(line) > yaml_indent or item.startswith("- ")):
                    kind, depth, yaml_indent = None, 0, None
            if kind and depth == 0 and yaml_indent is None:
                # Suite par antislash (commande shell) : une nouvelle clé ou option ferme la liste.
                if _DENY_KEY.search(line) or _ALLOW_KEY.search(line) or line.lstrip().startswith("-"):
                    kind = None
            scope, rest = kind, line
            if kind:
                depth, cont = _span_continues(line, depth, yaml_indent)
                if not cont:
                    kind = None
            else:
                deny, allow = _DENY_KEY.search(line), _ALLOW_KEY.search(line)
                key = deny or allow
                if key and not (deny and allow and allow.start() < deny.start()):
                    kind = scope = "deny" if deny else "allow"
                    rest = line[key.end() :]
                    yaml_indent = _indent(line) if line.rstrip().endswith(":") else None
                    depth, cont = _span_continues(rest, 0, yaml_indent)
                    if not cont:
                        kind, yaml_indent = None, None
            match = _RISKY_TOOLS.search(rest)
            if scope == "allow" and match and "signalé" not in line and "signale" not in line:
                errors.append(
                    f"{path} ligne {number} : outil autorisé à risque ({match.group(0)}) : "
                    "retire-le de la liste d'un sous-agent, ou signale-le sur la même ligne (« signalé »)"
                )
    return errors


_RULES = (
    _v1_required,
    _v2_process,
    _v3_architecture,
    _v4_api_key,
    _v5_secrets,
    _v6_env_files,
    _v7_eval_cases,
    _v8_python,
    _v9_data_files,
    _v10_variables,
    _v11_complete_code,
    _v12_readme,
    _v13_mermaid,
    _v14_compose_hardened,
    _v15_runbook_events,
    _v16_risky_tools,
    _v17_diagram_grammar,
    untrusted_rules.v18_resource_limits,
    untrusted_rules.v19_sandbox_secrets,
    untrusted_rules.v20_pinned_images,
    untrusted_rules.v21_isolation_proofs,
    untrusted_rules.v22_redos,
    _v23_system_design,
    _v24_output_check,
    _v25_controls_in_diagram,
)


def validate(output_dir: Path, level: str) -> list[str]:
    """Erreurs du dossier pour ce niveau ; liste vide = dossier accepté."""
    files, lenient = _read_files(output_dir)
    errors = _check_unreadable(files)
    for rule in _RULES:
        # Les secrets sont cherchés aussi dans les fichiers illisibles en UTF-8.
        errors += rule(lenient if rule is _v5_secrets else files, level)
    return errors
