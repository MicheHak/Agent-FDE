"""Scénarios E1 à E10 du front (mode démo), exécutés dans un vrai navigateur."""

import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

import pytest

from app import config, storage

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parents[2]
# Captures d'écran réécrites seulement sur demande : FDE_CAPTURES=docs/captures
CAPTURES = os.environ.get("FDE_CAPTURES")


@contextmanager
def server(data_dir: Path, **env: str):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    environ = {
        **os.environ,
        "FDE_FAKE_LLM": "1",
        "ACCESS_PASSWORD": "",
        "DATA_DIR": str(data_dir),
        "FRONTEND_DIR": str(ROOT / "frontend"),
        **env,
    }
    command = [sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", str(ROOT / "backend")]
    process = subprocess.Popen([*command, "--port", str(port)], env=environ, stdout=subprocess.DEVNULL)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        for _ in range(100):
            try:
                opener.open(f"{url}/api/health", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        yield url
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.fixture(scope="module")
def browser():
    # Repli sur le node et le Chrome du système si ceux de Playwright sont inutilisables.
    if shutil.which("node"):
        os.environ.setdefault("PLAYWRIGHT_NODEJS_PATH", shutil.which("node"))
    from playwright.sync_api import Error, sync_playwright

    with sync_playwright() as playwright:
        try:
            instance = playwright.chromium.launch()
        except Error:
            instance = playwright.chromium.launch(channel="chrome")
        yield instance
        instance.close()


@pytest.fixture(scope="module")
def app_url(tmp_path_factory):
    with server(tmp_path_factory.mktemp("data")) as url:
        yield url


# Politique de sécurité posée par Caddy en production (spec 08).
CSP = re.search(r'Content-Security-Policy "([^"]+)"', (ROOT / "specs/reference/Caddyfile").read_text())[1]


def _with_csp(route) -> None:
    response = route.fetch()
    route.fulfill(response=response, headers={**response.headers, "content-security-policy": CSP})


def new_page(browser, url: str, width: int = 1400, height: int = 900):
    page = browser.new_page(viewport={"width": width, "height": height})
    page.errors = []
    page.on("pageerror", lambda error: page.errors.append(str(error)))
    page.on("console", lambda m: page.errors.append(m.text) if m.type == "error" else None)
    page.route(f"{url}/", _with_csp)
    page.goto(url)
    return page


@pytest.fixture(scope="module")
def page(browser, app_url):
    instance = new_page(browser, app_url)
    yield instance
    instance.close()


def expect(target):
    from playwright.sync_api import expect as playwright_expect

    return playwright_expect(target)


def capture(page, name: str) -> None:
    if CAPTURES:
        page.screenshot(path=str(ROOT / CAPTURES / f"{name}.png"))


def send(page, message: str) -> None:
    expect(page.locator("#input")).to_be_enabled()
    page.fill("#input", message)
    page.press("#input", "Enter")


def test_e1_new_project(page):
    page.click("#btn-new")
    expect(page.locator("#chat-inner")).to_contain_text("Forward Deployed Engineer")
    expect(page.locator("#input")).to_be_enabled()
    expect(page.locator("#input")).to_have_attribute("placeholder", "Votre réponse…")
    expect(page.locator(".banner")).to_have_text("Mode démonstration : réponses simulées.")
    capture(page, "accueil")


def test_e2_streaming_and_level(page):
    send(page, "Je veux suivre mes concurrents")
    body = page.locator("#streaming .body")
    expect(body).to_contain_text("Merci")
    partial = len(body.inner_text())
    expect(page.locator("#input")).to_be_disabled()
    capture(page, "flux")
    expect(page.locator("#level-badge")).to_have_text("POC")
    expect(page.locator("#streaming")).to_have_count(0)
    assert partial < len(page.locator(".msg.assistant").last.inner_text())


def test_e3_build_starts(page):
    send(page, "Une personne, chaque semaine")
    expect(page.locator("#chat-inner")).to_contain_text("Validez-vous")
    send(page, "Je valide")
    expect(page.locator(".msg.system")).to_contain_text("Brief validé — construction du dossier lancée")
    expect(page.locator("#stepper li.current")).to_contain_text("Construction")
    expect(page.locator("#input")).to_have_attribute("placeholder", "Construction en cours…")
    expect(page.locator("#file-list button").first).to_be_visible(timeout=10_000)
    capture(page, "construction")


def test_e3b_workshop_streams_the_file_being_written(page):
    """Atelier (hors specs) : il s'ouvre seul et montre le fichier pendant son écriture."""
    expect(page.locator("#workshop")).to_have_class(re.compile(r"\bopen\b"), timeout=10_000)
    expect(page.locator("#ws-doc .ws-caret")).to_be_visible(timeout=10_000)
    expect(page.locator("#ws-state")).to_have_text("Écriture en cours")
    expect(page.locator("#ws-tree .ws-file.writing")).to_have_count(1)
    expect(page.locator("#agent-cursor")).to_be_visible()
    page.wait_for_timeout(1500)  # quelques lignes de plus, pour la capture
    capture(page, "atelier-direct")


def test_e4_dossier_ready(page):
    expect(page.locator("#chat-inner")).to_contain_text("Dossier prêt.", timeout=30_000)
    expect(page.locator("#btn-download")).to_be_enabled()
    expect(page.locator("#level-reason")).to_have_text("Démonstration")
    expect(page.locator("#chat-inner")).to_contain_text("À compléter par vous")
    expect(page.locator(".msg.assistant pre").last).to_be_in_viewport()
    expect(page.locator("#session-list .dot.done")).to_have_count(1)
    capture(page, "pret")


def test_e4b_workshop_shows_the_dossier_being_written(page):
    """Atelier (hors specs) : ouvert pendant la construction, il garde chaque fichier écrit."""
    workshop = page.locator("#workshop")
    expect(workshop).to_have_class(re.compile(r"\bopen\b"))
    expect(page.locator("#btn-workshop")).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#ws-sub")).to_contain_text("dossier prêt")
    expect(page.locator("#ws-tree .ws-file")).to_have_count(page.locator("#file-list button").count())
    page.locator('#ws-tree .ws-file[data-path="docs/02-process-mapping.md"]').click()
    expect(page.locator("#ws-path")).to_have_text("docs/02-process-mapping.md")
    expect(page.locator("#ws-state")).to_have_text("Enregistré")
    expect(page.locator("#ws-doc .diagram svg").first).to_be_visible(timeout=15_000)
    expect(page.locator("#ws-doc .ws-caret")).to_have_count(0)
    capture(page, "atelier")
    page.keyboard.press("Escape")
    expect(workshop).not_to_have_class(re.compile(r"\bopen\b"))
    expect(page.locator("#btn-explore")).to_be_visible()
    page.click("#btn-explore")
    expect(workshop).to_have_class(re.compile(r"\bopen\b"))
    page.click("#ws-close")
    expect(workshop).not_to_have_class(re.compile(r"\bopen\b"))
    assert not page.errors


def test_e5_mermaid_preview(page):
    button = page.locator('#file-list button[data-path="docs/02-process-mapping.md"]')
    button.click()
    expect(page.locator("#preview")).to_be_visible()
    expect(page.locator("#preview-body svg").first).to_be_visible(timeout=15_000)
    capture(page, "apercu")
    page.keyboard.press("Escape")
    expect(page.locator("#preview")).to_be_hidden()
    expect(button).to_be_focused()


def test_e6_download(page):
    with page.expect_download() as info:
        page.click("#btn-download")
    assert info.value.suggested_filename == "veille-concurrentielle.zip"
    assert Path(info.value.path()).stat().st_size > 0


def test_e7_reload_keeps_state(page):
    url, chat = page.url, page.locator("#chat-inner").inner_text()
    page.reload()
    expect(page.locator("#btn-download")).to_be_visible()
    expect(page.locator("#level-badge")).to_have_text("POC")
    assert page.url == url and re.search(r"#/s/\w+$", url)
    expect(page.locator("#chat-inner")).to_have_text(chat, use_inner_text=True)
    assert page.errors == []


def test_e8_no_script_injection(page):
    page.click("#btn-new")
    expect(page.locator("#stepper li.current")).to_contain_text("Découverte")
    send(page, '<img src=x onerror="window.__xss=1">')
    expect(page.locator("#level-badge")).to_have_text("POC")
    expect(page.locator(".msg.user img")).to_have_count(1)
    assert page.evaluate("window.__xss") is None


def test_e9_mobile_drawers(browser, app_url):
    page = new_page(browser, app_url, width=390, height=780)
    expect(page.locator("#session-list li").first).to_be_attached()
    expect(page.locator("#sidebar")).to_be_hidden()
    expect(page.locator("#panel")).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    capture(page, "mobile")
    page.click("#btn-sidebar")
    expect(page.locator("#sidebar")).to_be_visible()
    capture(page, "mobile-projets")
    page.click("#btn-panel")
    expect(page.locator("#panel")).to_be_visible()
    expect(page.locator("#sidebar")).to_be_hidden()
    page.mouse.click(10, 400)
    expect(page.locator("#panel")).to_be_hidden()
    page.close()


def test_e10_modification(page):
    page.locator("#session-list .open:has(.dot.done)").click()
    expect(page.locator("#input")).to_have_attribute("placeholder", "Demander une modification du dossier…")
    send(page, "Ajoute un résumé hebdomadaire")
    expect(page.locator("#stepper li.current")).to_contain_text("Construction")
    expect(page.locator("#stepper li.current")).to_contain_text("Dossier prêt", timeout=30_000)
    expect(page.locator('#file-list button[data-path="CHANGELOG.md"]')).to_be_visible()


def test_delete_asks_confirmation(page):
    items = page.locator("#session-list .session-item")
    count = items.count()
    items.first.locator(".delete").click()
    expect(page.locator("#confirm")).to_be_visible()
    page.click("#btn-confirm-cancel")
    expect(items).to_have_count(count)
    items.first.locator(".delete").click()
    page.click("#btn-confirm-ok")
    expect(items).to_have_count(count - 1)


def test_build_error_offers_resume(browser, tmp_path):
    with server(tmp_path, MAX_BUILD_TURNS="1") as url:
        page = new_page(browser, url)
        page.click("#btn-new")
        for message in ("Besoin", "Détails", "Je valide"):
            send(page, message)
        expect(page.locator("#error-alert")).to_be_visible(timeout=30_000)
        expect(page.locator("#stepper li.failed")).to_have_count(1)
        expect(page.locator("#btn-resume")).to_be_visible()
        expect(page.locator("#input")).to_be_disabled()
        capture(page, "erreur")
        page.click("#btn-reopen")
        expect(page.locator("#chat-inner")).to_contain_text("Entretien rouvert.")
        expect(page.locator("#input")).to_be_enabled()
        page.close()


def test_login_screen(browser, tmp_path):
    with server(tmp_path, ACCESS_PASSWORD="secret", ANTHROPIC_API_KEY="") as url:
        page = new_page(browser, url)
        expect(page.locator("#login")).to_be_visible()
        page.fill("#password", "faux")
        page.click("#login-form button")
        expect(page.locator("#login-error")).to_have_text("Mot de passe requis ou incorrect.")
        page.fill("#password", "secret")
        page.click("#login-form button")
        expect(page.locator("#login")).to_be_hidden()
        expect(page.locator(".banner")).to_contain_text("Modèle introuvable")
        page.click("#btn-new")
        expect(page.locator("#input")).to_be_enabled()
        page.close()


def test_privacy_hint_only_before_first_message(browser, tmp_path):
    text = "Évitez de coller des données personnelles réelles : anonymisez vos exemples."
    with server(tmp_path) as url:
        page = new_page(browser, url)
        hint = page.locator("#privacy-hint")
        expect(page.locator("#btn-new")).to_be_visible()
        expect(hint).to_be_hidden()
        page.click("#btn-new")
        expect(hint).to_be_visible()
        expect(hint).to_have_text(text)
        assert hint.bounding_box()["y"] > page.locator("#input").bounding_box()["y"]
        send(page, "Je veux suivre mes concurrents")
        expect(hint).to_be_hidden()
        expect(page.locator("#level-badge")).to_have_text("POC")
        expect(page.locator("#streaming")).to_have_count(0)
        page.reload()
        expect(page.locator("#level-badge")).to_have_text("POC")
        expect(hint).to_be_hidden()
        page.click("#btn-new")
        expect(hint).to_be_visible()
        page.close()


def test_header_shows_tokens_and_cost(browser, tmp_path):
    names = ("INPUT", "OUTPUT", "CACHE_READ", "CACHE_WRITE")
    prices = {f"PRICE_{name}_PER_MTOK": "1000" for name in names}
    with server(tmp_path, **prices) as url:
        page = new_page(browser, url)
        page.click("#btn-new")
        send(page, "Je veux suivre mes concurrents")
        expect(page.locator("#usage")).to_have_text(re.compile(r"↓ .*↑ · ≈ \d+,\d{2} \$"))
        page.close()


def test_failed_turn_restores_the_typed_text(browser, tmp_path):
    """US-03 CA5 : le tour échoue, le message d'erreur s'affiche et la saisie est remise."""
    frame = 'data: {"type": "error", "message": "Le service est indisponible."}\n\n'
    with server(tmp_path) as url:
        page = new_page(browser, url)
        page.route("**/messages", lambda r: r.fulfill(content_type="text/event-stream", body=frame))
        page.click("#btn-new")
        send(page, "Je veux suivre mes concurrents")
        expect(page.locator(".toast")).to_have_text("Le service est indisponible.")
        expect(page.locator("#input")).to_have_value("Je veux suivre mes concurrents")
        expect(page.locator("#input")).to_be_enabled()
        page.close()


def test_invalid_diagram_shows_source_and_warning(browser, tmp_path, monkeypatch):
    """US-08 CA2 : un diagramme invalide ne casse pas le reste de l'aperçu."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    text = "```mermaid\nflowchart LR\n  A -->\n```\n\nSuite du document.\n"
    session = storage.new_session()
    session.update(phase="done", files=[{"path": "schema.md", "bytes": len(text)}])
    storage.save(session)
    out = storage.out_dir(session["id"])
    out.mkdir(parents=True, exist_ok=True)
    (out / "schema.md").write_text(text, encoding="utf-8")
    with server(tmp_path) as url:
        page = new_page(browser, url)
        page.click('#file-list button[data-path="schema.md"]')
        body = page.locator("#preview-body")
        expect(body.locator(".alert")).to_have_text("Diagramme non affichable", timeout=15_000)
        expect(body.locator("pre code.language-mermaid")).to_contain_text("A -->")
        expect(body).to_contain_text("Suite du document.")
        expect(body.locator("svg")).to_have_count(0)
        page.close()


ZOOM_DOC = """# Processus

```mermaid
flowchart LR
  S(["Demande"]):::start ==> AG{{"Préparer"}}:::agent ==> V{"Valider"}:::approval
  AG -.-> DB[("Historique")]:::db
  G@{ shape: trap-t, label: "Filtrer" }
  C@{ shape: trap-b, label: "Contrôler" }
  G:::guard --> AG --> C:::check
```

**Légende** : texte écrit par le modèle.

#### Zoom : Préparer

```mermaid
flowchart LR
  %% zoom: AG
  I[/"Demande"/]:::io ==> L{{"Lire"}}:::agent
```

**Légende** : autre texte.

Suite du document.
"""


def test_diagram_legend_and_zoom(browser, tmp_path, monkeypatch):
    """Grammaire des diagrammes : légende dessinée, couleurs ajoutées, zoom à la souris et au clavier."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    session = storage.new_session()
    session.update(phase="done", files=[{"path": "process.md", "bytes": len(ZOOM_DOC)}])
    storage.save(session)
    out = storage.out_dir(session["id"])
    out.mkdir(parents=True, exist_ok=True)
    (out / "process.md").write_text(ZOOM_DOC, encoding="utf-8")
    with server(tmp_path) as url:
        page = new_page(browser, url)
        page.click('#file-list button[data-path="process.md"]')
        body = page.locator("#preview-body")
        node = body.locator("g.zoomable")
        expect(node).to_have_count(1, timeout=15_000)
        legend = body.locator(".diagram-block > .diagram-legend")
        labels = ("Début", "Action de l'agent IA", "Validation humaine", "Base de données")
        labels += ("Garde-fou d'entrée", "Contrôle de sortie", "Cliquer pour le détail")
        for label in labels:
            expect(legend).to_contain_text(label)
        expect(body).not_to_contain_text("texte écrit par le modèle")
        expect(body).not_to_contain_text("Zoom : Préparer")
        expect(body).to_contain_text("Suite du document.")
        node.click()
        expect(body.locator(".diagram-zoom-head strong")).to_have_text("Zoom : Préparer")
        expect(body.locator(".diagram-zoom .diagram-legend")).to_contain_text("Entrée / sortie")
        body.locator(".diagram-zoom-head button").click()
        expect(body.locator(".diagram-zoom")).to_have_count(0)
        expect(node).to_be_focused()
        page.keyboard.press("Enter")
        expect(body.locator(".diagram-zoom .diagram svg")).to_be_visible()
        assert page.errors == []
        page.close()


@pytest.mark.parametrize(("days", "text"), [("90", "Projets conservés 90 jours"), ("0", "")])
def test_retention_is_shown_under_the_project_list(browser, tmp_path, days, text):
    """US-12 CA2 : la durée de conservation figure au bas de la liste, si elle est définie."""
    with server(tmp_path, RETENTION_DAYS=days) as url:
        page = new_page(browser, url)
        expect(page.locator(".banner")).to_be_visible()  # configuration chargée
        mention = page.locator("#retention")
        expect(mention).to_have_text(text)
        expect(mention).to_be_visible(visible=bool(text))
        page.close()


# --- questions structurées (évolution F2) ---


@contextmanager
def _open_with_ask(browser, tmp_path, questions=None):
    """Projet démo après un premier échange ; `questions` remplace l'ask servi à la vue."""
    with server(tmp_path) as url:
        page = new_page(browser, url)
        page.click("#btn-new")
        send(page, "Je veux suivre mes concurrents")
        expect(page.locator(".ask")).to_be_visible(timeout=15_000)
        if questions is not None:
            def patch(route):
                body = route.fetch().json()
                body["ask"] = questions
                route.fulfill(json=body)

            page.route(re.compile(r".*/api/sessions/[^/?]+$"), patch)
            page.reload()
            expect(page.locator(".ask")).to_be_visible()
        yield page
        page.close()


def test_ask_single_and_scale_send_readable_answer(browser, tmp_path):
    with server(tmp_path) as url:
        page = new_page(browser, url)
        page.click("#btn-new")
        send(page, "Je veux suivre mes concurrents")
        expect(page.locator(".ask")).to_be_visible(timeout=15_000)
        expect(page.locator(".ask-value")).to_contain_text("personnes")
        expect(page.locator(".ask button[type=submit]")).to_be_disabled()
        page.get_by_label("Chaque semaine").check()
        lo, hi = page.locator(".ask-min").inner_text(), page.locator(".ask-max").inner_text()
        mn, mx = page.locator(".ask input[type=range]").get_attribute("min"), page.locator(
            ".ask input[type=range]"
        ).get_attribute("max")
        assert lo.startswith(mn) and hi.startswith(mx) and "personnes" in lo and "personnes" in hi
        capture(page, "questions")
        before = page.locator(".ask-value").inner_text()
        page.locator(".ask input[type=range]").press("ArrowRight")
        after = page.locator(".ask-value").inner_text()
        assert after != before and "personnes" in after
        page.click(".ask button[type=submit]")
        expect(page.locator(".ask")).to_have_count(0)
        last = page.locator(".msg.user .body").last
        expect(last).to_contain_text("À quelle fréquence l'agent sera-t-il utilisé ? : Chaque semaine")
        expect(last).to_contain_text(f" : {after}")
        page.close()


def test_ask_multi_with_other_and_yesno(browser, tmp_path):
    questions = [
        {"id": "m", "text": "Quelles sources ?", "type": "multi", "options": ["Web", "Mails"]},
        {"id": "y", "text": "Données personnelles ?", "type": "yesno", "allow_other": False},
    ]
    with _open_with_ask(browser, tmp_path, questions) as page:
        submit = page.locator(".ask button[type=submit]")
        expect(submit).to_be_disabled()
        page.get_by_label("Web").check()
        page.get_by_label("Autre…").check()
        expect(page.locator(".ask-other")).to_be_visible()
        expect(submit).to_be_disabled()  # « Autre » sans texte
        page.fill(".ask-other", "Slack")
        page.get_by_label("Non").check()
        expect(submit).to_be_enabled()
        submit.click()
        expect(page.locator(".msg.user .body").last).to_contain_text("Quelles sources ? : Web, Slack")
        expect(page.locator(".msg.user .body").last).to_contain_text("Données personnelles ? : Non")
        # une ligne par question : retour à la ligne visible (<br>)
        assert page.locator(".msg.user .body br").count() >= 1


def test_ask_yesno_single_question_and_free_typing_disables(browser, tmp_path):
    questions = [{"id": "y", "text": "Données personnelles ?", "type": "yesno"}]
    with _open_with_ask(browser, tmp_path, questions) as page:
        page.get_by_label("Oui").check()
        page.click(".ask button[type=submit]")
        expect(page.locator(".msg.user .body").last).to_contain_text("Données personnelles ? : Oui")


def test_ask_disappears_when_user_types_freely(browser, tmp_path):
    with _open_with_ask(browser, tmp_path) as page:
        send(page, "Plutôt un texte libre")
        expect(page.locator(".ask")).to_have_count(0)


def test_ask_usable_on_mobile(browser, tmp_path):
    with server(tmp_path) as url:
        page = new_page(browser, url, 390, 800)
        page.click("#btn-sidebar")
        page.click("#btn-new")
        send(page, "Je veux suivre mes concurrents")
        expect(page.locator(".ask")).to_be_visible(timeout=15_000)
        box = page.locator(".ask").bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= 390
        capture(page, "questions-mobile")
        page.close()


def _building_view(client_session: dict, **progress) -> dict:
    base = {
        "state": "running", "turn": 3, "max_turns": 90, "files_written": 20, "files_expected": 50,
        "last_file": "docs/process.md", "started_at": 0, "last_activity_at": 0,
        "elapsed_seconds": 125, "idle_seconds": 5,
    }
    return {**client_session, "phase": "building", "progress": {**base, **progress}}


def test_progress_banner_running_stalled_and_reload(browser, tmp_path):
    import json as jsonlib

    with server(tmp_path) as url:
        page = new_page(browser, url, 1400, 900)
        stored = page.evaluate("fetch('/api/sessions', {method: 'POST'}).then(r => r.json())")
        session_id = stored["id"]
        page.goto(f"{url}/#/s/{session_id}")
        mode = {"idle": 5, "state": "running", "written": 20}

        def fake(route):
            view = _building_view(
                stored, idle_seconds=mode["idle"], state=mode["state"], files_written=mode["written"]
            )
            if mode["state"] == "error":
                view["phase"] = "error"
            route.fulfill(status=200, content_type="application/json", body=jsonlib.dumps(view))

        page.route(f"**/api/sessions/{session_id}", fake)
        page.reload()
        banner = page.locator("#build-progress")
        expect(banner).to_be_visible()
        expect(page.locator("#progress-title")).to_have_text("Construction en cours…")
        expect(page.locator("#progress-detail")).to_contain_text("étape 3 / 90")
        expect(page.locator("#progress-detail")).to_contain_text("docs/process.md")
        expect(page.locator("#progress-detail")).to_contain_text("estimation 40 %")
        expect(page.locator("#progress-time")).to_contain_text("2 min")
        expect(page.locator("#progress-alert")).to_be_hidden()
        capture(page, "progression")
        mode["idle"] = 400
        expect(page.locator("#progress-alert")).to_contain_text("Aucune activité depuis", timeout=8_000)
        mode["written"] = 50
        expect(page.locator("#progress-detail")).to_contain_text("estimation 95 %", timeout=8_000)
        mode["written"] = 55
        expect(page.locator("#progress-detail")).to_contain_text(
            "estimation dépassée, construction toujours en cours", timeout=8_000
        )
        mode["state"] = "error"
        expect(page.locator("#progress-title")).to_have_text("Erreur", timeout=8_000)
        expect(page.locator("#btn-progress-resume")).to_be_visible()
        page.close()


def test_progress_banner_flux_lost_and_mobile(browser, tmp_path):
    import json as jsonlib

    with server(tmp_path) as url:
        page = new_page(browser, url, 390, 800)
        stored = page.evaluate("fetch('/api/sessions', {method: 'POST'}).then(r => r.json())")
        session_id = stored["id"]
        page.goto(f"{url}/#/s/{session_id}")
        down = {"on": False}

        def fake(route):
            if down["on"]:
                route.abort()
            else:
                route.fulfill(
                    status=200, content_type="application/json", body=jsonlib.dumps(_building_view(stored))
                )

        page.route(f"**/api/sessions/{session_id}", fake)
        page.reload()
        expect(page.locator("#build-progress")).to_be_visible()
        down["on"] = True
        expect(page.locator("#progress-alert")).to_contain_text("reconnexion", timeout=10_000)
        down["on"] = False
        expect(page.locator("#progress-alert")).to_be_hidden(timeout=10_000)
        capture(page, "progression-mobile")
        page.close()


def test_progress_banner_real_build_ends_ready(browser, tmp_path):
    with server(tmp_path) as url:
        page = new_page(browser, url)
        page.click("#btn-new")
        for message in ("Besoin", "Détails", "Je valide"):
            send(page, message)
        expect(page.locator("#progress-title")).to_have_text("Dossier prêt", timeout=30_000)
        expect(page.locator("#progress-bar")).to_have_attribute("style", re.compile("100%"))
        page.reload()
        expect(page.locator("#progress-title")).to_have_text("Dossier prêt")
        page.close()


def test_progress_stream_cut_then_reconnects(browser, tmp_path):
    import json as jsonlib

    with server(tmp_path) as url:
        page = new_page(browser, url)
        stored = page.evaluate("fetch('/api/sessions', {method: 'POST'}).then(r => r.json())")
        session_id = stored["id"]
        page.goto(f"{url}/#/s/{session_id}")
        flux = {"cut": True, "calls": 0}
        frame = {"type": "progress", "phase": "building", **_building_view(stored)["progress"]}

        def events(route):
            flux["calls"] += 1
            if flux["cut"]:
                route.abort()
            else:
                body = f"data: {jsonlib.dumps(frame)}\n\n"
                route.fulfill(status=200, content_type="text/event-stream", body=body)

        page.route(f"**/api/sessions/{session_id}/build/events", events)
        page.route(
            f"**/api/sessions/{session_id}",
            lambda route: route.fulfill(
                status=200, content_type="application/json", body=jsonlib.dumps(_building_view(stored))
            ),
        )
        page.reload()
        expect(page.locator("#progress-alert")).to_contain_text("Flux perdu", timeout=10_000)
        flux["cut"] = False
        expect(page.locator("#progress-alert")).to_be_hidden(timeout=15_000)
        assert flux["calls"] >= 2
        page.close()
