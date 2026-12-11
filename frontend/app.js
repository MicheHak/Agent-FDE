// Front de l'Agent FDE : module unique, sans framework.

const WELCOME =
  "Bonjour, je suis votre **Forward Deployed Engineer**. Je vais vous poser quelques questions pour " +
  "comprendre votre besoin, puis je vous livrerai un dossier complet, prêt à déployer, pour l'agent IA " +
  "qu'il vous faut.\n\n**Pour commencer : quel problème voulez-vous résoudre, et pour qui ?**";
const PLACEHOLDERS = {
  discovery: "Votre réponse…",
  building: "Construction en cours…",
  done: "Demander une modification du dossier…",
};
const LEVELS = { poc: "POC", equipe: "ÉQUIPE", production: "PRODUCTION" };
const STEPS = ["Découverte", "Construction", "Dossier prêt"];
const WHO = { user: "Vous", assistant: "FDE" };
const POLL_MS = 2500;
const RENDER_MS = 80;
const LOST = "Connexion perdue, nouvel essai…";
const STALL_SECONDS = 300;
const PROGRESS_TITLES = { running: "Construction en cours…", ready: "Dossier prêt", error: "Erreur" };

const $ = (id) => document.getElementById(id);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// --- state ---

// `streaming` : null ou { sessionId, userText, text } pendant un tour.
const state = { token: "", sessions: [], current: null, streaming: null, pollTimer: null, config: null };

// --- api ---

class ApiError extends Error {
  constructor(status, detail) {
    super(detail);
    this.status = status;
  }
}

async function request(path, options = {}) {
  const headers = { "X-Access-Token": state.token, ...(options.body ? { "Content-Type": "application/json" } : {}) };
  let res;
  try {
    res = await fetch(path, { ...options, headers });
  } catch {
    throw new ApiError(0, LOST);
  }
  if (res.ok) return res;
  const body = await res.json().catch(() => ({}));
  if (res.status === 401) showLogin();
  throw new ApiError(res.status, body.detail || "Erreur interne");
}

async function api(path, options) {
  const res = await request(path, options);
  return res.status === 204 ? null : res.json();
}

// Renvoie la vue (202, modification) ou null après lecture complète du flux SSE.
async function streamMessage(id, text, handle) {
  const res = await request(`/api/sessions/${id}/messages`, { method: "POST", body: JSON.stringify({ text }) });
  if (!res.headers.get("Content-Type").startsWith("text/event-stream")) return res.json();
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let i;
    while ((i = buffer.indexOf("\n\n")) >= 0) {
      const frame = buffer.slice(0, i);
      buffer = buffer.slice(i + 2);
      for (const line of frame.split("\n")) {
        if (line.startsWith("data: ")) handle(JSON.parse(line.slice(6)));
      }
    }
  }
  return null;
}

// --- render ---

function toast(message) {
  if ([...$("toasts").children].some((t) => t.textContent === message)) return;
  const node = el("div", "toast", message);
  $("toasts").append(node);
  setTimeout(() => node.remove(), 6000);
}

function renderBanners() {
  const messages = [];
  if (state.config?.models_ok === false) messages.push("Modèle introuvable ou clé API invalide : vérifiez le fichier .env.");
  if (state.config?.demo_mode) messages.push("Mode démonstration : réponses simulées.");
  $("banners").replaceChildren(...messages.map((m) => el("div", "banner", m)));
  const days = state.config?.retention_days;
  $("retention").hidden = !days;
  $("retention").textContent = days ? `Projets conservés ${days} jours` : "";
  document.documentElement.style.setProperty("--header-bottom", `${document.querySelector(".topbar").getBoundingClientRect().bottom}px`);
}

function renderSessions() {
  const items = state.sessions.map((s) => {
    const li = el("li", `session-item${s.id === state.current?.id ? " active" : ""}`);
    const open = el("button", "open");
    open.type = "button";
    open.append(el("span", `dot ${s.phase}`), el("span", "title", s.title));
    open.addEventListener("click", () => actions.openSession(s.id));
    const remove = el("button", "delete", "×");
    remove.type = "button";
    remove.setAttribute("aria-label", `Supprimer le projet ${s.title}`);
    remove.addEventListener("click", () => actions.deleteSession(s));
    li.append(open, remove);
    return li;
  });
  $("session-list").replaceChildren(...items);
}

function messageNode(role, text) {
  const node = el("div", `msg ${role}`);
  if (WHO[role]) node.append(el("div", "who", WHO[role]));
  const body = el("div", "body");
  body.innerHTML = md(text, role === "user");
  node.append(body);
  return node;
}

// --- questions structurées (évolution hors specs : événement `ask`) ---

// Réponse lisible : une ligne « question : réponse » par question.
function askAnswerText(questions, answers) {
  return questions.map((q, i) => `${q.text} : ${answers[i]}`).join("\n");
}

function askChoice(label, type, name, onPick) {
  const wrap = el("label", "ask-choice");
  const input = el("input");
  input.type = type;
  input.name = name;
  input.addEventListener("change", () => onPick(input));
  wrap.append(input, el("span", "", label));
  return { wrap, input };
}

// Contrôle d'une question ; `report(valeur|null)` signale la réponse courante.
function askControl(q, index, report) {
  const box = el("div", "ask-controls");
  const name = `ask-${q.id}-${index}`;
  const other = q.allow_other !== false && (q.type === "single" || q.type === "multi");
  if (q.type === "scale") {
    const range = el("input");
    Object.assign(range, { type: "range", min: q.min, max: q.max, step: q.step || 1 });
    range.value = Math.round((q.min + q.max) / 2 / (q.step || 1)) * (q.step || 1);
    const out = el("output", "ask-value");
    const sync = () => {
      out.textContent = `${range.value}${q.unit ? ` ${q.unit}` : ""}`;
      report(out.textContent);
    };
    range.addEventListener("input", sync);
    range.setAttribute("aria-label", q.text);
    const unit = q.unit ? ` ${q.unit}` : "";
    const bounds = el("div", "ask-bounds");
    bounds.append(el("span", "ask-min"), el("span", "ask-max"));
    bounds.firstChild.textContent = `${q.min}${unit}`;
    bounds.lastChild.textContent = `${q.max}${unit}`;
    box.append(range, bounds, out);
    sync();
    return box;
  }
  const options = q.type === "yesno" ? ["Oui", "Non"] : q.options;
  const multi = q.type === "multi";
  const text = el("input", "ask-other");
  text.type = "text";
  text.placeholder = "Votre réponse…";
  text.hidden = true;
  text.setAttribute("aria-label", "Autre réponse");
  let otherBox = null;
  const refresh = () => {
    const picked = [...box.querySelectorAll("input.pick:checked")].map((i) => i.value);
    const free = otherBox?.checked ? text.value.trim() : null;
    text.hidden = !otherBox?.checked;
    if (otherBox?.checked && !free) return report(null);
    const all = free ? [...picked, free] : picked;
    report(all.length ? all.join(", ") : null);
  };
  const row = el("div", q.type === "yesno" ? "ask-options inline" : "ask-options");
  options.forEach((label) => {
    const c = askChoice(label, multi ? "checkbox" : "radio", name, refresh);
    c.input.className = "pick";
    c.input.value = label;
    row.append(c.wrap);
  });
  if (other) {
    const c = askChoice("Autre…", multi ? "checkbox" : "radio", name, refresh);
    otherBox = c.input;
    row.append(c.wrap);
  }
  text.addEventListener("input", refresh);
  box.append(row);
  if (other) box.append(text);
  return box;
}

function askNode(questions) {
  const node = el("form", "ask");
  node.setAttribute("aria-label", "Questions du FDE");
  const answers = questions.map(() => null);
  const submit = el("button", "btn btn-primary", "Valider");
  submit.type = "submit";
  submit.disabled = true;
  questions.forEach((q, i) => {
    const group = el("fieldset", "ask-q");
    group.append(el("legend", "", q.text));
    group.append(askControl(q, i, (value) => {
      answers[i] = value;
      submit.disabled = answers.some((a) => !a);
    }));
    node.append(group);
  });
  node.append(submit);
  node.addEventListener("submit", (event) => {
    event.preventDefault();
    if (answers.some((a) => !a)) return;
    node.querySelectorAll("input, button").forEach((n) => { n.disabled = true; });
    $("input").value = askAnswerText(questions, answers);
    send();
  });
  return node;
}

function nearBottom() {
  const chat = $("chat");
  return chat.scrollHeight - chat.scrollTop - chat.clientHeight <= 80;
}

function scrollDown() {
  $("chat").scrollTop = $("chat").scrollHeight;
}

// Le tour en cours n'appartient qu'à la session qui l'a lancé.
const activeStream = () => (state.streaming?.sessionId === state.current?.id ? state.streaming : null);

function renderChat() {
  const session = state.current;
  const stick = nearBottom();
  let nodes;
  if (!session) {
    nodes = [messageNode("assistant", WELCOME), el("p", "empty", "Créez un projet avec « + Nouveau projet » pour commencer.")];
  } else {
    nodes = [messageNode("assistant", WELCOME), ...session.chat.map((m) => messageNode(m.role, m.text))];
    const stream = activeStream();
    if (session.ask && !stream && session.phase === "discovery") nodes.push(askNode(session.ask));
    if (stream) {
      // Le serveur peut déjà avoir enregistré le message envoyé (retour sur le projet).
      const last = session.chat.at(-1);
      if (!(last?.role === "user" && last.text === stream.userText)) nodes.push(messageNode("user", stream.userText));
      const reply = messageNode("assistant", stream.text);
      reply.id = "streaming";
      reply.querySelector(".body").classList.add("cursor");
      nodes.push(reply);
    }
  }
  $("chat-inner").replaceChildren(...nodes);
  if (stick) scrollDown();
}

function renderComposer() {
  const phase = state.current?.phase;
  const enabled = !state.streaming && (phase === "discovery" || phase === "done");
  $("input").disabled = !enabled;
  $("btn-send").disabled = !enabled;
  $("input").placeholder = PLACEHOLDERS[phase] || "";
  // Minimisation des données (spec 08) : rappel tant qu'aucun message n'a été envoyé.
  $("privacy-hint").hidden = !state.current || !!activeStream() || state.current.chat.some((m) => m.role === "user");
}

function renderStepper(phase) {
  const current = { discovery: 0, building: 1, error: 1, done: 2 }[phase];
  const items = STEPS.map((label, i) => {
    const className = i < current ? "done" : i > current ? "" : phase === "error" ? "failed" : "current";
    const li = el("li", className);
    const mark = className === "done" ? "✓" : className === "failed" ? "!" : String(i + 1);
    li.append(el("span", "num", mark), label);
    return li;
  });
  $("stepper").replaceChildren(...items);
}

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} o`;
  return `${(bytes / 1024).toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} Ko`;
}

function renderFiles(files) {
  const dirOf = (path) => path.slice(0, path.lastIndexOf("/") + 1);
  const sorted = [...files].sort((a, b) => dirOf(a.path).localeCompare(dirOf(b.path)) || a.path.localeCompare(b.path));
  const focused = document.activeElement?.dataset?.path;
  const items = [];
  let dir = "";
  for (const file of sorted) {
    if (dirOf(file.path) !== dir) {
      dir = dirOf(file.path);
      items.push(el("li", "dir", dir));
    }
    const button = el("button");
    button.type = "button";
    button.dataset.path = file.path;
    button.title = file.path;
    button.append(el("span", "", file.path.slice(dir.length)), el("span", "size", formatSize(file.bytes)));
    button.addEventListener("click", () => actions.previewFile(file.path, button));
    const li = el("li");
    li.append(button);
    items.push(li);
  }
  $("file-list").replaceChildren(...items);
  if (focused) $("file-list").querySelector(`[data-path="${CSS.escape(focused)}"]`)?.focus();
  $("files-title").textContent = `Fichiers (${files.length})`;
}

function renderLog(events) {
  const items = [...events].reverse().map((event) => {
    const li = el("li");
    const time = new Date(event.t * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
    li.append(el("time", "", time), event.text);
    return li;
  });
  $("log").replaceChildren(...items);
}

function formatDuration(seconds) {
  const m = Math.floor(seconds / 60);
  return m ? `${m} min ${String(seconds % 60).padStart(2, "0")} s` : `${seconds} s`;
}

// Bandeau de progression sous la conversation ; le temps avance localement entre deux relevés.
function renderProgress() {
  const session = state.current;
  const progress = session?.progress;
  const visible = !!progress && ["building", "done", "error"].includes(session.phase);
  const wasHidden = $("build-progress").hidden;
  const stick = nearBottom();
  $("build-progress").hidden = !visible;
  if (!visible) return;
  const sinceView = Math.floor((Date.now() - (session.viewAt || Date.now())) / 1000);
  const idle = progress.idle_seconds + sinceView;
  const running = progress.state === "running";
  const ratio = progress.files_expected ? progress.files_written / progress.files_expected : 0;
  const percent = running ? Math.min(95, Math.round(ratio * 100)) : progress.state === "ready" ? 100 : Math.min(95, Math.round(ratio * 100));
  $("build-progress").className = `progress ${progress.state}`;
  $("progress-title").textContent = PROGRESS_TITLES[progress.state] || "";
  $("progress-time").textContent = `Temps écoulé : ${formatDuration(progress.elapsed_seconds + (running ? sinceView : 0))}`;
  $("progress-bar").style.width = `${percent}%`;
  $("progress-bar-wrap").title = `Estimation : ${percent} %`;
  const turn = `étape ${progress.turn} / ${progress.max_turns}`;
  const files = `${progress.files_written} fichier(s) écrit(s)${progress.files_expected ? ` sur ~${progress.files_expected} attendus` : ""}`;
  const last = progress.last_file ? ` · dernier : ${progress.last_file}` : "";
  const exceeded = running && progress.files_expected && progress.files_written > progress.files_expected;
  const estimate = exceeded ? "estimation dépassée, construction toujours en cours" : `estimation ${percent} %`;
  const review = running && progress.review ? `${progress.review} · ` : "";
  $("progress-detail").textContent = `${review}${turn} · ${files}${last} · barre : ${estimate}`;
  let alert = "";
  if (running && (state.lost || state.streamDown)) alert = "Flux perdu : reconnexion automatique en cours…";
  else if (running && idle >= STALL_SECONDS) alert = `Aucune activité depuis ${Math.floor(idle / 60)} min : la construction semble bloquée.`;
  $("progress-alert").hidden = !alert;
  $("progress-alert").textContent = alert;
  $("btn-progress-resume").hidden = progress.state !== "error";
  // Le bandeau réduit la zone de chat : on reste collé en bas s'il l'était.
  if (wasHidden && stick) scrollDown();
}

function renderPanel() {
  const session = state.current;
  for (const id of ["stepper-card", "level-card", "actions-card", "files-card", "log-card"]) $(id).hidden = true;
  if (!session) return;
  $("stepper-card").hidden = false;
  renderStepper(session.phase);
  if (session.level) {
    $("level-card").hidden = false;
    $("level-badge").className = `badge ${session.level}`;
    $("level-badge").textContent = LEVELS[session.level];
    $("level-reason").textContent = session.level_reason || "";
  }
  const { phase } = session;
  $("actions-card").hidden = phase !== "done" && phase !== "error";
  $("btn-download").hidden = phase !== "done";
  $("btn-resume").hidden = phase !== "error";
  $("btn-reopen").hidden = phase !== "done" && phase !== "error";
  $("error-alert").hidden = phase !== "error";
  $("error-alert").textContent = session.error || "";
  $("files-card").hidden = !session.files.length;
  renderFiles(session.files);
  $("log-card").hidden = !session.events.length;
  renderLog(session.events);
}

function renderUsage() {
  const session = state.current;
  if (!session) {
    $("usage").textContent = "";
    return;
  }
  const short = (n) => (n >= 1000 ? `${Math.round(n / 1000)}k` : String(n));
  const u = session.usage;
  const input = u.input_tokens + u.cache_read_input_tokens + u.cache_creation_input_tokens;
  let text = `${short(input)} ↓ · ${short(u.output_tokens)} ↑`;
  if (session.cost_usd !== null) {
    text += ` · ≈ ${session.cost_usd.toLocaleString("fr-FR", { minimumFractionDigits: 2 })} $`;
  }
  $("usage").textContent = text;
}

function renderAll() {
  renderSessions();
  renderChat();
  renderComposer();
  renderPanel();
  renderUsage();
  renderProgress();
}

// --- markdown ---

function md(text, breaks = false) {
  if (breaks) text = text.replace(/\n/g, "  \n"); // saut de ligne visible
  return DOMPurify.sanitize(marked.parse(text));
}

// Grammaire des diagrammes : mêmes styles et couleurs que la section « Diagrammes » de build-system.md.
const DIAGRAM_KINDS = {
  start: ["Début", "#e7f6ec", "#1f8a4c", "pill"],
  finish: ["Fin", "#eceff3", "#3f4650", "pill"],
  human: ["Action humaine", "#e8f1fd", "#2563eb", "round"],
  agent: ["Action de l'agent IA", "#f1ebfe", "#7c3aed", "hex"],
  service: ["Composant / service", "#ffffff", "#334155", "rect"],
  decision: ["Décision", "#fff6d6", "#b7791f", "diamond"],
  approval: ["Validation humaine", "#ffead5", "#ea580c", "diamond"],
  db: ["Base de données", "#e3f5ef", "#0f766e", "cyl"],
  doc: ["Document", "#f8fafc", "#64748b", "doc"],
  ext: ["Système externe", "#e9ecf1", "#1e293b", "ext"],
  io: ["Entrée / sortie", "#e6f4fc", "#0284c7", "io"],
  wait: ["Attente / délai", "#f4f4f5", "#71717a", "delay"],
};
const DIAGRAM_LINKS = [
  ["thick", /==/, "Chemin principal"],
  ["plain", /--[^.]/, "Flux secondaire"],
  ["dot", /-\./, "Asynchrone / notification"],
];
const ZOOM_LINE = /^\s*%%\s*zoom:\s*([A-Za-z_]\w*)\s*$/m;
const SVG_NS = "http://www.w3.org/2000/svg";

function classDef(kind) {
  const [, fill, stroke] = DIAGRAM_KINDS[kind];
  const width = kind === "agent" || kind === "approval" ? 2 : 1.5;
  return `classDef ${kind} fill:${fill},stroke:${stroke},stroke-width:${width}px,color:#111${kind === "wait" ? ",stroke-dasharray:4 3" : ""}`;
}

function usedKinds(src) {
  return Object.keys(DIAGRAM_KINDS).filter((k) => new RegExp(`:::\\s*${k}\\b|^\\s*class\\s.+\\s${k}\\s*;?\\s*$`, "m").test(src));
}

// Couleurs de la grammaire pour un flowchart qui ne les définit pas lui-même.
function withDiagramStyles(src) {
  if (!/^\s*(flowchart|graph)\b/.test(src)) return src;
  const missing = usedKinds(src).filter((k) => !new RegExp(`^\\s*classDef\\s+${k}\\b`, "m").test(src));
  return missing.length ? `${src.trimEnd()}\n${missing.map((k) => `  ${classDef(k)}`).join("\n")}\n` : src;
}

function glyph(markup) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 34 22");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = markup; // balisage fixe, aucune donnée du dossier
  return svg;
}

function kindGlyph(kind) {
  const [, fill, stroke, shape] = DIAGRAM_KINDS[kind];
  const a = `fill="${fill}" stroke="${stroke}" stroke-width="1.6"`;
  return glyph({
    pill: `<rect x="2" y="3" width="30" height="16" rx="8" ${a}/>`,
    round: `<rect x="2" y="3" width="30" height="16" rx="4" ${a}/>`,
    rect: `<rect x="2" y="3" width="30" height="16" ${a}/>`,
    hex: `<polygon points="7,3 27,3 32,11 27,19 7,19 2,11" ${a}/>`,
    diamond: `<polygon points="17,1 32,11 17,21 2,11" ${a}/>`,
    cyl: `<path d="M6 5v12c0 2.5 22 2.5 22 0V5" ${a}/><ellipse cx="17" cy="5" rx="11" ry="3" ${a}/>`,
    doc: `<path d="M3 3h28v14c-7-4-14 4-28 0z" ${a}/>`,
    ext: `<rect x="2" y="3" width="30" height="16" ${a}/><path d="M6 3v16M28 3v16" stroke="${stroke}" stroke-width="1.6"/>`,
    io: `<polygon points="7,3 32,3 27,19 2,19" ${a}/>`,
    delay: `<path d="M2 3h20a8 8 0 0 1 0 16H2z" ${a}/>`,
  }[shape]);
}

function linkGlyph(kind) {
  const width = kind === "thick" ? 3.2 : 1.6;
  const dash = kind === "dot" ? ' stroke-dasharray="3 3"' : "";
  return glyph(`<line x1="2" y1="11" x2="26" y2="11" stroke="#475569" stroke-width="${width}"${dash}/><polygon points="25,6 33,11 25,16" fill="#475569"/>`);
}

// Légende construite à partir des styles et des traits réellement présents dans le schéma.
function diagramLegend(src, zoomable) {
  const items = usedKinds(src).map((k) => [kindGlyph(k), DIAGRAM_KINDS[k][0]]);
  const body = src.split("\n").slice(1).filter((line) => !line.trim().startsWith("%%") && !/^\s*(classDef|class|style|linkStyle)\s/.test(line));
  for (const [kind, re, label] of DIAGRAM_LINKS) if (body.some((line) => re.test(line))) items.push([linkGlyph(kind), label]);
  if (/^\s*subgraph\b/m.test(src)) items.push([glyph('<rect x="1" y="2" width="32" height="18" rx="3" fill="#f7f8fa" stroke="#d4d9e0"/>'), "Cadre = périmètre"]);
  if (zoomable) items.push([glyph('<circle cx="17" cy="11" r="8" style="fill:var(--accent)"/><path d="M13 11h8M17 7v8" stroke="#fff" stroke-width="2"/>'), "Cliquer pour le détail"]);
  if (!items.length) return null;
  const legend = el("div", "diagram-legend");
  legend.append(el("strong", "", "Légende"));
  for (const [svg, label] of items) {
    const item = el("span");
    item.append(svg, el("span", "", label));
    legend.append(item);
  }
  return legend;
}

const DIAGRAM_CONFIG = {
  startOnLoad: false,
  securityLevel: "strict",
  theme: "base",
  themeVariables: {
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif",
    fontSize: "14px",
    primaryColor: "#ffffff",
    primaryBorderColor: "#334155",
    primaryTextColor: "#111111",
    lineColor: "#475569",
    clusterBkg: "#f7f8fa",
    clusterBorder: "#d4d9e0",
    edgeLabelBackground: "#ffffff",
  },
  flowchart: { curve: "basis", nodeSpacing: 34, rankSpacing: 48, padding: 12, wrappingWidth: 170 },
};

let mermaidCount = 0;

async function drawDiagram(src) {
  const id = `mermaid-${++mermaidCount}`;
  try {
    const { svg } = await mermaid.render(id, withDiagramStyles(src));
    // Mermaid assainit lui-même sa sortie (securityLevel « strict »).
    const figure = el("div", "diagram");
    const doc = new DOMParser().parseFromString(svg, "text/html");
    figure.append(...doc.body.childNodes);
    return { id, figure };
  } catch {
    document.getElementById(`d${id}`)?.remove();
    return null;
  }
}

// Un schéma large ne rétrécit pas sous 75 % de sa taille : au-delà, il défile horizontalement.
function fitDiagram(figure) {
  const svg = figure.querySelector("svg");
  const natural = parseFloat(svg?.style.maxWidth) || 0;
  if (natural > figure.clientWidth) svg.style.minWidth = `${Math.round(natural * 0.75)}px`;
}

function startsWith(node, tags, text) {
  return node && tags.includes(node.tagName) && node.textContent.trim().replace(/^[*_\s]+/, "").startsWith(text);
}

// La légende écrite dans le fichier est remplacée par la légende dessinée.
function takeLegend(pre) {
  const next = pre.nextElementSibling;
  if (startsWith(next, ["P"], "Légende")) next.remove();
}

function addZoomBadge(node) {
  const box = node.getBBox();
  const badge = document.createElementNS(SVG_NS, "g");
  badge.setAttribute("class", "zoom-badge");
  badge.setAttribute("transform", `translate(${box.x + box.width - 6},${box.y + 6})`);
  // Styles en ligne : la feuille de style de Mermaid, propre au schéma, l'emporterait sur une classe.
  badge.innerHTML =
    '<circle r="10" style="fill:var(--accent);stroke:#fff;stroke-width:2px"/>' +
    '<path d="M-4.5 0h9M0 -4.5v9" style="fill:none;stroke:#fff;stroke-width:2.2px"/>';
  node.append(badge);
}

// Rend la forme `target` du schéma parent cliquable ; son détail s'ouvre sous le schéma.
function attachZoom(parent, target, src) {
  const re = new RegExp(`^${parent.id}-flowchart-${target}-\\d+$`);
  const node = [...parent.figure.querySelectorAll("g.node")].find((g) => re.test(g.id));
  if (!node) return false;
  const name = node.textContent.trim();
  node.classList.add("zoomable");
  node.setAttribute("tabindex", "0");
  node.setAttribute("role", "button");
  node.setAttribute("aria-label", `Voir le détail : ${name}`);
  addZoomBadge(node);
  const open = async () => {
    parent.figure.querySelectorAll("g.zoomable.on").forEach((g) => g.classList.remove("on"));
    node.classList.add("on");
    const panel = el("div", "diagram-zoom");
    const head = el("div", "diagram-zoom-head");
    const close = el("button", "btn", "Fermer");
    close.type = "button";
    close.addEventListener("click", () => {
      panel.remove();
      node.classList.remove("on");
      node.focus();
    });
    head.append(el("strong", "", `Zoom : ${name}`), close);
    const detail = await drawDiagram(src);
    panel.append(head, detail ? detail.figure : el("div", "alert", "Diagramme non affichable"));
    if (detail) panel.append(diagramLegend(src, false) || "");
    parent.panel.replaceChildren(panel);
    if (detail) fitDiagram(detail.figure);
    panel.scrollIntoView({ block: "nearest" });
  };
  node.addEventListener("click", open);
  node.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      open();
    }
  });
  return true;
}

async function renderMermaidIn(element) {
  let parent = null; // dernier schéma principal rendu, cible des zooms qui le suivent
  for (const code of element.querySelectorAll("pre > code.language-mermaid")) {
    const pre = code.parentElement;
    const src = code.textContent;
    const target = ZOOM_LINE.exec(src)?.[1];
    if (target && parent && attachZoom(parent, target, src)) {
      if (startsWith(pre.previousElementSibling, ["H1", "H2", "H3", "H4", "H5", "H6"], "Zoom")) pre.previousElementSibling.remove();
      takeLegend(pre);
      pre.remove();
      parent.refreshLegend();
      continue;
    }
    const drawn = await drawDiagram(src);
    if (!drawn) {
      pre.after(el("div", "alert", "Diagramme non affichable"));
      if (!target) parent = null;
      continue;
    }
    takeLegend(pre);
    const wrap = el("div", "diagram-block");
    const panel = el("div");
    let legend = diagramLegend(src, false);
    wrap.append(drawn.figure, legend || "", panel);
    pre.replaceWith(wrap);
    fitDiagram(drawn.figure);
    if (target) continue; // zoom sans forme correspondante : schéma ordinaire
    parent = { ...drawn, panel };
    parent.refreshLegend = () => {
      const next = diagramLegend(src, true);
      if (legend) legend.replaceWith(next);
      else drawn.figure.after(next);
      legend = next;
    };
  }
}
// --- actions ---

let previewOrigin = null;
let previewText = "";
let pendingDelete = null;

function setCurrent(session) {
  state.current = session ? { ...session, viewAt: Date.now() } : null;
  history.replaceState(null, "", session ? `#/s/${session.id}` : location.pathname);
}

async function refreshSessions() {
  state.sessions = await api("/api/sessions");
  renderSessions();
}

// Applique une vue reçue du serveur, si son projet est toujours affiché.
function applyView(view) {
  if (state.current?.id !== view.id) return;
  state.current = { ...view, viewAt: Date.now() };
  state.lost = false;
  renderAll();
  if (view.phase === "building") {
    startPolling();
    startStream();
  } else stopAll();
}

async function guard(task) {
  try {
    await task();
  } catch (error) {
    if (error.status !== 401) toast(error.message);
  }
}

function closeDrawers() {
  $("sidebar").classList.remove("open");
  $("panel").classList.remove("open");
}

const actions = {
  login: (password) =>
    guard(async () => {
      $("login-error").textContent = "";
      try {
        await api("/api/login", { method: "POST", body: JSON.stringify({ password }) });
      } catch (error) {
        $("login-error").textContent = error.message;
        return;
      }
      state.token = password;
      localStorage.setItem("fde_token", password);
      $("login").hidden = true;
      $("password").value = "";
      await loadSessions();
    }),

  newSession: () =>
    guard(async () => {
      const view = await api("/api/sessions", { method: "POST" });
      stopAll();
      setCurrent(view);
      closeDrawers();
      await refreshSessions();
      renderAll();
      $("input").focus();
    }),

  openSession: (id) =>
    guard(async () => {
      const view = await api(`/api/sessions/${id}`);
      stopAll();
      setCurrent(view);
      closeDrawers();
      applyView(view);
      scrollDown();
    }),

  deleteSession(session) {
    pendingDelete = session.id;
    $("confirm-text").textContent = `Supprimer le projet « ${session.title} » et son dossier ?`;
    $("confirm").hidden = false;
    $("btn-confirm-cancel").focus();
  },

  confirmDelete: () =>
    guard(async () => {
      const id = pendingDelete;
      $("confirm").hidden = true;
      await api(`/api/sessions/${id}`, { method: "DELETE" });
      if (state.current?.id === id) {
        stopAll();
        setCurrent(null);
      }
      await refreshSessions();
      renderAll();
    }),

  send: () => send(),

  resume: () => guard(async () => applyView(await api(`/api/sessions/${state.current.id}/resume`, { method: "POST" }))),

  reopen: () =>
    guard(async () => {
      applyView(await api(`/api/sessions/${state.current.id}/reopen`, { method: "POST" }));
      await refreshSessions();
    }),

  download: () =>
    guard(async () => {
      const res = await request(`/api/sessions/${state.current.id}/download`);
      const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition"))?.[1] || "dossier.zip";
      const url = URL.createObjectURL(await res.blob());
      const link = el("a");
      link.href = url;
      link.download = name;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }),

  previewFile: (path, origin) =>
    guard(async () => {
      const res = await request(`/api/sessions/${state.current.id}/files?path=${encodeURIComponent(path)}`);
      previewText = await res.text();
      previewOrigin = origin;
      $("preview-title").textContent = path;
      const body = $("preview-body");
      if (path.endsWith(".md")) body.innerHTML = md(previewText);
      else body.replaceChildren(el("pre", "", previewText));
      $("btn-copy").textContent = "Copier";
      $("preview").hidden = false;
      $("btn-close").focus();
      if (path.endsWith(".md")) await renderMermaidIn(body);
    }),
};

function closeModals() {
  if (!$("preview").hidden) {
    $("preview").hidden = true;
    // La liste a pu être re-rendue pendant l'aperçu : retrouver le bouton par son chemin.
    const path = previewOrigin?.dataset.path;
    $("file-list").querySelector(`[data-path="${CSS.escape(path || "")}"]`)?.focus();
  }
  $("confirm").hidden = true;
}

function autoGrow() {
  const input = $("input");
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight + 2, 200)}px`;
}

let renderTimer = null;

function renderStreamSoon() {
  if (renderTimer) return;
  renderTimer = setTimeout(() => {
    renderTimer = requestAnimationFrame(() => {
      renderTimer = null;
      const body = document.querySelector("#streaming .body");
      const stream = activeStream();
      if (!body || !stream) return;
      const stick = nearBottom();
      body.innerHTML = md(stream.text);
      if (stick) scrollDown();
    });
  }, RENDER_MS);
}

// Traite un événement SSE ; renvoie le message d'erreur éventuel.
function handleEvent(stream, event) {
  const shown = state.current?.id === stream.sessionId;
  if (event.type === "text") {
    stream.text += event.text;
    renderStreamSoon();
  } else if (event.type === "ask" && shown) {
    state.current.ask = event.questions;
  } else if (event.type === "level" && shown) {
    Object.assign(state.current, { level: event.level, level_reason: event.reason });
    renderPanel();
  }
}

async function send() {
  const text = $("input").value.trim();
  const session = state.current;
  if (!text || !session || state.streaming || $("input").disabled) return;
  const stream = { sessionId: session.id, userText: text, text: "" };
  state.streaming = stream;
  session.ask = null; // réponse ou texte libre : les widgets ne servent plus
  $("input").value = "";
  autoGrow();
  if (session.phase === "discovery") renderChat();
  scrollDown();
  renderComposer();
  let failure = null;
  try {
    // `build_started` : la session est rechargée à la fin du flux, ce qui lance l'interrogation.
    await streamMessage(session.id, text, (event) => {
      if (event.type === "error") failure = event.message;
      else handleEvent(stream, event);
    });
  } catch (error) {
    failure = error.status === 401 ? null : error.message;
  }
  state.streaming = null;
  if (failure && state.current?.id === session.id) {
    $("input").value = text;
    autoGrow();
  }
  if (failure) toast(failure);
  else $("announce").textContent = "Réponse reçue";
  await guard(async () => {
    await refreshSessions();
    if (state.current) applyView(await api(`/api/sessions/${state.current.id}`));
  });
  renderChat();
  renderComposer();
}

// --- polling ---

function stopPolling() {
  clearTimeout(state.pollTimer);
  state.pollTimer = null;
}

// Arrêt complet : sondage et flux (changement de projet, fin de construction).
function stopAll() {
  stopPolling();
  stopStream();
  state.streamDown = false;
}

// Flux SSE de progression (fetch + getReader) ; reconnexion automatique s'il casse.
function stopStream() {
  clearTimeout(state.streamTimer);
  state.streamAbort?.abort();
  state.streamAbort = null;
  state.streamId = null;
}

function onProgressFrame(frame) {
  if (!state.current || state.current.id !== state.streamId) return;
  const { type, phase, ...progress } = frame;
  state.current = { ...state.current, progress, viewAt: Date.now() };
  state.streamDown = false;
  renderProgress();
}

async function readProgressStream(id, signal) {
  const res = await fetch(`/api/sessions/${id}/build/events`, { headers: { "X-Access-Token": state.token }, signal });
  if (!res.ok) throw new ApiError(res.status, "flux indisponible");
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    let i;
    while ((i = buffer.indexOf("\n\n")) >= 0) {
      const frame = buffer.slice(0, i);
      buffer = buffer.slice(i + 2);
      for (const line of frame.split("\n")) {
        if (line.startsWith("data: ")) onProgressFrame(JSON.parse(line.slice(6)));
      }
    }
  }
}

function startStream() {
  const id = state.current?.id;
  if (!id || state.streamId === id) return;
  stopStream();
  state.streamId = id;
  const controller = new AbortController();
  state.streamAbort = controller;
  readProgressStream(id, controller.signal)
    .catch((error) => {
      if (controller.signal.aborted || error.status === 401 || error.status === 404) return null;
      return "lost";
    })
    .then((outcome) => {
      if (controller.signal.aborted || state.streamAbort !== controller) return;
      state.streamAbort = null;
      state.streamId = null;
      state.streamDown = outcome === "lost";
      // Fin normale : la construction est finie, le sondage prend le relais ; sinon, perte du flux.
      if (state.current?.phase !== "building") return;
      if (outcome === "lost") renderProgress();
      state.streamTimer = setTimeout(startStream, 3000);
    });
}

function startPolling() {
  stopPolling();
  const id = state.current.id;
  const timer = setTimeout(async () => {
    let view = null;
    try {
      view = await api(`/api/sessions/${id}`);
    } catch (error) {
      if (error.status === 401 || error.status === 404) return;
      toast(LOST);
      state.lost = true;
      renderProgress();
    }
    // Un autre projet a pu être ouvert pendant la requête.
    if (state.pollTimer !== timer) return;
    if (!view) startPolling();
    else if (view.phase === "building") {
      const chatChanged = view.chat.length !== state.current.chat.length;
      state.current = { ...view, viewAt: Date.now() };
      state.lost = false;
      if (chatChanged) renderChat();
      renderPanel();
      renderUsage();
      renderProgress();
      startPolling();
    } else {
      applyView(view);
      await guard(refreshSessions);
    }
  }, POLL_MS);
  state.pollTimer = timer;
}

// --- init ---

function showLogin() {
  stopAll();
  $("login").hidden = false;
  $("password").focus();
}

async function loadSessions() {
  await refreshSessions();
  const wanted = /^#\/s\/([\w-]+)$/.exec(location.hash)?.[1];
  const target = state.sessions.find((s) => s.id === wanted) || state.sessions[0];
  if (target) await actions.openSession(target.id);
  else {
    setCurrent(null);
    renderAll();
  }
}

function bindEvents() {
  $("btn-new").addEventListener("click", actions.newSession);
  $("btn-send").addEventListener("click", actions.send);
  $("btn-resume").addEventListener("click", actions.resume);
  $("btn-progress-resume").addEventListener("click", actions.resume);
  setInterval(renderProgress, 1000);
  $("btn-reopen").addEventListener("click", actions.reopen);
  $("btn-download").addEventListener("click", actions.download);
  $("input").addEventListener("input", autoGrow);
  $("input").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      actions.send();
    }
  });
  $("login-form").addEventListener("submit", (event) => {
    event.preventDefault();
    actions.login($("password").value);
  });
  $("btn-close").addEventListener("click", closeModals);
  $("btn-confirm-cancel").addEventListener("click", closeModals);
  $("btn-confirm-ok").addEventListener("click", actions.confirmDelete);
  $("btn-copy").addEventListener("click", () =>
    guard(async () => {
      await navigator.clipboard.writeText(previewText);
      $("btn-copy").textContent = "Copié";
    }),
  );
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeModals();
  });
  for (const [button, drawer, other] of [["btn-sidebar", "sidebar", "panel"], ["btn-panel", "panel", "sidebar"]]) {
    $(button).addEventListener("click", () => {
      $(other).classList.remove("open");
      $(drawer).classList.toggle("open");
    });
  }
  document.addEventListener("click", (event) => {
    // composedPath : la cible a pu être retirée du DOM par un re-rendu.
    const path = event.composedPath();
    if (["sidebar", "panel", "btn-sidebar", "btn-panel", "preview", "confirm"].some((id) => path.includes($(id)))) return;
    closeDrawers();
  });
}

async function init() {
  mermaid.initialize(DIAGRAM_CONFIG);
  bindEvents();
  state.token = localStorage.getItem("fde_token") || "";
  renderAll();
  await guard(async () => {
    state.config = await api("/api/config");
    renderBanners();
    if (state.config.auth_required && !state.token) showLogin();
    else await loadSessions();
  });
}

init();
