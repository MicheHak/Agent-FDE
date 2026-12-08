"""Évaluation des dossiers générés à partir des briefs de référence (specs 10, niveau 3).

Usage : python evals/run_dossier_evals.py [--levels poc,equipe,production]
        [--max-tokens-total N] [--skip-docker] [--out DIR]
Appelle la vraie API Anthropic (coûteux) : à lancer à la main, jamais en CI.
Sans --skip-docker, construit et démarre du code écrit par le modèle sur cette machine.
"""

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "evals")]

from run_interview_evals import Budget, BudgetExceeded, _fill  # noqa: E402

from app import blueprints, build, config, discovery, llm, storage  # noqa: E402

BRIEFS_DIR = ROOT / "evals" / "briefs"
REPORTS_DIR = ROOT / "evals" / "reports"
LEVELS = discovery.LEVELS
DEFAULT_MAX_TOKENS = 6_000_000
CRITERIA = (
    "coherence",
    "fidelite_brief",
    "professionnalisme",
    "proportionnalite",
    "actionnabilite",
    "securite",
)
MIN_NOTE = 3.5
MAX_FILE_CHARS = 6_000
MAX_TOTAL_CHARS = 300_000
PRIORITY = ("docs/", "app/", ".env.example", "docker-compose.yml", "README.md")
MERMAID_IMAGE = "minlag/mermaid-cli"
STARTUP_WAIT = 30
COMMAND_TIMEOUT = 900


# --- Docker (X3 à X5) ---


def run_command(command: list[str], cwd: Path) -> tuple[int, str]:
    """(code de sortie, sortie) ; une commande absente ou trop longue est un échec."""
    try:
        done = subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=COMMAND_TIMEOUT
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, type(exc).__name__
    return done.returncode, done.stdout + done.stderr


def _containers(output: str) -> list[dict]:
    """`docker compose ps --format json` : un tableau ou un objet par ligne selon la version."""
    found: list[dict] = []
    for line in output.splitlines():
        if line.startswith(("{", "[")):
            data = json.loads(line)
            found += data if isinstance(data, list) else [data]
    return found


def _started(containers: list[dict]) -> bool:
    """Au moins un conteneur, aucun en redémarrage, aucun arrêté en erreur."""
    return bool(containers) and all(
        c.get("State") == "running" or (c.get("State") == "exited" and c.get("ExitCode") == 0)
        for c in containers
    )


def _service(project: Path) -> str:
    services = yaml.safe_load((project / "docker-compose.yml").read_text(encoding="utf-8"))["services"]
    return next((n for n, s in services.items() if "build" in (s or {})), next(iter(services)))


def _run_tests(compose: list[str], project: Path) -> bool | None:
    """X4 ; None quand pytest n'est pas dans l'image (« non exécutable »)."""
    command = [*compose, "run", "--rm", _service(project), "python", "-m", "pytest", "-q"]
    code, output = run_command(command, project)
    if "No module named pytest" in output:
        return None
    return code == 0


def check_compose(output_dir: Path, level: str) -> dict:
    """X3 et X4 dans une copie du dossier, démontée dans tous les cas."""
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "projet"
        shutil.copytree(output_dir, project)
        shutil.copy(project / ".env.example", project / ".env")
        compose = ["docker", "compose", "-p", f"fde-eval-{level}-{os.getpid()}"]
        try:
            up = all(run_command([*compose, *args], project)[0] == 0 for args in (["build"], ["up", "-d"]))
            if up:
                time.sleep(STARTUP_WAIT)
                up = _started(
                    _containers(run_command([*compose, "ps", "-a", "--format", "json"], project)[1])
                )
            tests = _run_tests(compose, project) if up and level != "poc" else None
        finally:
            run_command([*compose, "down", "-v"], project)
    return {"X3": up, "X4": tests}


def check_mermaid(output_dir: Path) -> tuple[bool, list[str]]:
    """X5 : (tous les diagrammes se rendent, diagrammes en échec)."""
    diagrams = [
        (f"{path.relative_to(output_dir).as_posix()}, diagramme {index}", "\n".join(block))
        for path in sorted(output_dir.rglob("*.md"))
        for index, block in enumerate(blueprints._mermaid_blocks(path.read_text("utf-8")), start=1)
    ]
    failed = []
    with tempfile.TemporaryDirectory() as tmp:
        docker = ["docker", "run", "--rm", "-u", str(os.getuid()), "-v", f"{tmp}:/data", MERMAID_IMAGE]
        for number, (name, source) in enumerate(diagrams, start=1):
            (Path(tmp) / f"{number}.mmd").write_text(source + "\n", encoding="utf-8")
            args = ["-i", f"/data/{number}.mmd", "-o", f"/data/{number}.svg"]
            if run_command([*docker, *args], Path(tmp))[0] != 0:
                failed.append(name)
    return bool(diagrams) and not failed, failed


# --- Juge (X6) ---


def _rank(path: str) -> tuple[int, str]:
    for rank, prefix in enumerate(PRIORITY):
        if path == prefix or (prefix.endswith("/") and path.startswith(prefix)):
            return rank, path
    return len(PRIORITY), path


def judge_material(output_dir: Path) -> tuple[str, str]:
    """(arborescence, contenus tronqués par fichier et au total, par priorité)."""
    files = {
        p.relative_to(output_dir).as_posix(): p
        for p in output_dir.rglob("*")
        if p.is_file() and not p.is_symlink()
    }
    tree = "\n".join(f"{name}  {files[name].stat().st_size}" for name in sorted(files))
    parts, room = [], MAX_TOTAL_CHARS
    for name in sorted(files, key=_rank):
        body = files[name].read_text("utf-8", errors="replace")[:MAX_FILE_CHARS]
        part = f'<fichier chemin="{name}">\n{body}\n</fichier>\n'[:room]
        if not part:
            break
        parts.append(part)
        room -= len(part)
    return tree, "".join(parts)


async def judge_dossier(brief: dict, output_dir: Path) -> dict | None:
    """Évaluation du juge, ou None si sa réponse n'est pas un objet JSON."""
    tree, content = judge_material(output_dir)
    system = _fill(
        "judge-dossier",
        {
            "brief_json": json.dumps(brief, ensure_ascii=False),
            "file_tree": tree,
            "files_content": content,
            "level": brief["level"],
        },
    )
    final = await llm.stream_message(
        model=config.MODEL_DISCOVERY,
        max_tokens=config.DISCOVERY_MAX_TOKENS,
        system=llm.system_block(system),
        messages=[{"role": "user", "content": "Rends ton évaluation."}],
        tools=[],
    )
    answer = "".join(b["text"] for b in llm.to_dicts(final.content) if b["type"] == "text")
    try:
        return json.loads(answer[answer.index("{") : answer.rindex("}") + 1])
    except ValueError:
        return None


# --- Évaluation d'un niveau ---


def finalize_rejections(messages: list[dict]) -> int:
    """X2 : nombre de `finalize` refusés dans l'historique de construction."""
    blocks = [b for m in messages for b in m["content"]]
    calls = {b["id"] for b in blocks if b["type"] == "tool_use" and b["name"] == "finalize"}
    return sum(
        b["type"] == "tool_result" and b["tool_use_id"] in calls and bool(b.get("is_error")) for b in blocks
    )


async def evaluate(level: str, out: Path, budget: Budget, skip_docker: bool) -> dict:
    brief = json.loads((BRIEFS_DIR / f"brief-{level}.json").read_text(encoding="utf-8"))
    session = storage.new_session()
    started, used = time.monotonic(), budget.used
    discovery.launch_build(session, brief)
    await build.tasks[session["id"]]
    session = storage.load(session["id"])
    output_dir = storage.out_dir(session["id"])
    shutil.make_archive(str(out / level), "zip", output_dir)
    if session["phase"] != "done" and budget.used >= budget.limit:
        raise BudgetExceeded
    checks = {"X1": session["phase"] == "done", "X2": finalize_rejections(session["build_messages"])}
    checks |= {"X3": None, "X4": None, "X5": None}
    duration = round(time.monotonic() - started)
    failed_diagrams: list[str] = []
    if not skip_docker and checks["X1"]:
        checks |= check_compose(output_dir, level)
        checks["X5"], failed_diagrams = check_mermaid(output_dir)
    judge = await judge_dossier(brief, output_dir) or {}
    return {
        "level": level,
        "checks": checks,
        "failed_diagrams": failed_diagrams,
        "judge": judge,
        "tokens": budget.used - used,
        "build_seconds": duration,
        "error": session["error"],
    }


# --- Exécution et rapport ---


def summarize(results: list[dict], complete: bool) -> dict:
    notes = {}
    for criterion in CRITERIA:
        values = [(r["judge"].get("notes") or {}).get(criterion) for r in results]
        usable = bool(values) and all(isinstance(v, int | float) for v in values)
        notes[criterion] = round(sum(values) / len(values), 2) if usable else None
    passed = (
        complete
        and bool(results)
        and all(r["checks"][name] is True for r in results for name in ("X1", "X3", "X5"))
        and all(n is not None and n >= MIN_NOTE for n in notes.values())
    )
    return {"verdict": "RÉUSSI" if passed else "ÉCHEC", "complete": complete, "notes": notes}


def _markdown(report: dict) -> str:
    summary = report["summary"]
    words = {True: "oui", False: "non", None: "non exécuté"}
    lines = ["# Évaluation des dossiers", "", f"**Verdict : {summary['verdict']}**", ""]
    if not summary["complete"]:
        lines += ["Rapport partiel : plafond de tokens atteint ou exécution en cours.", ""]
    lines += [f"Tokens consommés : {report['tokens']}", ""]
    lines += ["| Niveau | X1 | X2 (rejets) | X3 | X4 | X5 | Tokens | Durée (s) |", "|---" * 8 + "|"]
    for r in report["levels"]:
        c = r["checks"]
        cells = [r["level"], words[c["X1"]], c["X2"], words[c["X3"]], words[c["X4"]], words[c["X5"]]]
        lines.append("| " + " | ".join(map(str, [*cells, r["tokens"], r["build_seconds"]])) + " |")
    lines += ["", "Moyennes du juge (X6) : " + json.dumps(summary["notes"], ensure_ascii=False)]
    for r in report["levels"]:
        lines += ["", f"## {r['level']}", ""]
        lines.append("- Juge : " + json.dumps(r["judge"], ensure_ascii=False))
        if r["failed_diagrams"]:
            lines.append("- Diagrammes en échec : " + " ; ".join(r["failed_diagrams"]))
        if r["error"]:
            lines.append(f"- Erreur : {r['error']}")
    return "\n".join(lines) + "\n"


@contextmanager
def isolated_app(budget: Budget):
    """Stockage temporaire ; chaque appel au modèle est compté et borné par le budget."""
    data_dir, stream = config.DATA_DIR, llm.stream_message

    async def counted(**kwargs):
        budget.check()
        final = await stream(**kwargs)
        counter = {"usage": {}}
        llm.add_usage(counter, final.usage)
        budget.add(counter["usage"])
        return final

    with tempfile.TemporaryDirectory() as tmp:
        config.DATA_DIR, llm.stream_message = Path(tmp), counted
        try:
            yield
        finally:
            config.DATA_DIR, llm.stream_message = data_dir, stream


async def run(
    levels: list[str], out: Path, max_tokens_total: int = DEFAULT_MAX_TOKENS, skip_docker: bool = False
) -> dict:
    """Évalue les niveaux ; le rapport est réécrit après chacun."""
    out.mkdir(parents=True, exist_ok=True)
    budget, results = Budget(max_tokens_total), []

    def write(complete: bool) -> dict:
        report = {"summary": summarize(results, complete), "tokens": budget.used, "levels": results}
        (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "report.md").write_text(_markdown(report), encoding="utf-8")
        return report

    with isolated_app(budget):
        for level in levels:
            try:
                budget.check()
                results.append(await evaluate(level, out, budget, skip_docker))
            except BudgetExceeded:
                return write(False)
            write(False)
    return write(True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--levels", default=",".join(LEVELS), help="niveaux séparés par des virgules")
    parser.add_argument("--max-tokens-total", type=int, default=DEFAULT_MAX_TOKENS)
    parser.add_argument("--skip-docker", action="store_true", help="ne pas vérifier X3 à X5")
    parser.add_argument("--out", type=Path, help="dossier du rapport")
    args = parser.parse_args(argv)
    levels = args.levels.split(",")
    if unknown := [level for level in levels if level not in LEVELS]:
        raise SystemExit(f"Niveau inconnu : {', '.join(unknown)}")
    if not config.ANTHROPIC_API_KEY:
        print("ANTHROPIC_API_KEY est absente : évaluation impossible.", file=sys.stderr)
        return 2
    out = args.out or REPORTS_DIR / time.strftime("%Y%m%d-%H%M%S")
    report = asyncio.run(run(levels, out, args.max_tokens_total, args.skip_docker))
    print(f"Verdict : {report['summary']['verdict']} — rapport : {out / 'report.md'}")
    return 0 if report["summary"]["verdict"] == "RÉUSSI" else 1


if __name__ == "__main__":
    raise SystemExit(main())
