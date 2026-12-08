# 14 — Charte et spécification du front

Thème **clair uniquement**. Ton : outil de cabinet de conseil — sobre, lisible, sans effet décoratif. Pas d'emoji dans l'interface.

**Référence visuelle obligatoire** : `reference/frontend/mockup.html` (ouvrir dans un navigateur). Son CSS est la base de `frontend/styles.css` : reprendre les jetons, les classes et les identifiants **tels quels**.

## Jetons

| Rôle | Variable | Valeur |
|---|---|---|
| Fond de page | `--bg` | `#f6f5f1` |
| Surfaces (cartes, barres) | `--surface` | `#ffffff` |
| Surfaces secondaires (colonnes) | `--surface-2` | `#faf9f6` |
| Bordures | `--border`, `--border-strong` | `#e3e0d8`, `#cfcbc0` |
| Texte | `--text`, `--text-2`, `--text-3` | `#1c1b18`, `#5d5a52`, `#8a867c` |
| Accent (actions principales, étape courante) | `--accent`, `--accent-hover`, `--accent-soft` | `#0f5c4d`, `#0b4a3e`, `#e4f0ec` |
| Bulle utilisateur | `--user-bubble` | `#edf1f7` |
| Avertissement | `--warn`, `--warn-soft` | `#9a5b00`, `#fbf1dd` |
| Erreur | `--danger`, `--danger-soft` | `#a3261e`, `#fbe9e7` |
| Succès | `--ok` | `#1d6b3a` |
| Rayons | `--radius`, `--radius-sm` | `10px`, `6px` |
| Police | `--font` | pile système (aucune police distante) |
| Chasse fixe | `--mono` | pile système |

Taille de base 15 px, interligne 1,55. Largeur de lecture du chat : 760 px max. Contraste texte/fond ≥ 4,5:1 (les valeurs ci-dessus le respectent ; ne pas utiliser `--text-3` pour du texte essentiel).

## Fichiers

```
frontend/
├── index.html        # structure de la maquette, sans contenu d'exemple
├── styles.css        # CSS de la maquette + modale, connexion, toasts
├── app.js            # toute la logique (module ES, pas de framework)
└── vendor/           # marked, DOMPurify, mermaid — fichiers locaux, versions notées dans vendor/VERSIONS.txt
```

Les bibliothèques sont **servies localement** (`frontend/vendor/`), pas depuis un CDN : la politique CSP reste `script-src 'self'` et l'app fonctionne sans accès externe. Téléchargement à l'étape 8 (voir le plan).

## Structure de `app.js`

Un seul module, organisé en sections dans cet ordre :

| Section | Contenu |
|---|---|
| `state` | Objet unique : `{ token, sessions, current, streaming, pollTimer, config }` |
| `api` | `api(path, options)` : ajoute `X-Access-Token`, gère 401 (→ écran de connexion), lève une erreur avec `detail` sinon. `streamMessage(id, text, handlers)` : POST + lecture SSE |
| `render` | `renderSessions()`, `renderChat()`, `renderPanel()`, `renderUsage()`. Fonctions pures de `state` vers le DOM |
| `markdown` | `md(text)` = `DOMPurify.sanitize(marked.parse(text))`. `renderMermaidIn(element)` |
| `actions` | `login`, `newSession`, `openSession`, `deleteSession`, `send`, `resume`, `reopen`, `download`, `previewFile` |
| `polling` | `startPolling()` / `stopPolling()` : `GET /api/sessions/{id}` toutes les 2,5 s tant que `phase == "building"` |
| `init` | Lecture du jeton dans `localStorage`, `GET /api/config`, chargement des sessions, ouverture de la dernière |

Règles :
- Jamais de `innerHTML` avec une chaîne non passée par `md()`. Les textes simples (titres, chemins, journal) utilisent `textContent`.
- Le message utilisateur s'affiche via `md()` comme les autres (donc assaini).
- Identifiant de session courant conservé dans `location.hash` (`#/s/<id>`) pour survivre au rechargement.

## Lecture du flux SSE

```js
const res = await fetch(`/api/sessions/${id}/messages`, {
  method: "POST",
  headers: { "Content-Type": "application/json", "X-Access-Token": state.token },
  body: JSON.stringify({ text }),
});
// res.ok faux -> lire le JSON d'erreur et l'afficher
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
      // les lignes commençant par ":" sont des keep-alive : ignorées
    }
  }
}
```

## Comportements

| Sujet | Règle |
|---|---|
| Streaming | Le texte reçu s'accumule dans une chaîne ; le message en cours est re-rendu avec `md()` au plus toutes les 80 ms (`requestAnimationFrame` + délai) ; classe `cursor` sur le corps pendant le flux. Si le tour produit plusieurs segments de texte (avant et après un outil), ils sont concaténés avec un saut de paragraphe |
| Défilement | Défilement automatique vers le bas, sauf si l'utilisateur est remonté de plus de 80 px |
| Saisie | `Entrée` envoie, `Maj+Entrée` saute une ligne ; hauteur automatique jusqu'à 200 px ; désactivée pendant un flux et en phases `building` / `error` |
| Erreur de flux | Le message en cours est retiré, le texte de l'utilisateur est remis dans la zone de saisie, un toast rouge affiche le message |
| `build_started` | Recharger la session (`GET`), démarrer l'interrogation |
| Interrogation | À chaque réponse : mettre à jour fichiers, journal, usage. Quand `phase` quitte `building` : arrêter, re-rendre le chat (le message de fin est dans `chat`) |
| Aperçu de fichier | Modale plein écran sur mobile, 900 px max sinon. `.md` : `md()` puis rendu Mermaid. Autres : `<pre>` avec `textContent`. Boutons « Copier » et « Fermer » ; `Échap` ferme ; le focus revient au bouton d'origine |
| Mermaid | `mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "neutral" })`. Pour chaque `pre > code.language-mermaid` : `mermaid.render(id, code)` dans un `try/catch` ; en cas d'échec, garder le code et ajouter un encart « Diagramme non affichable » |
| Suppression | Confirmation dans une petite modale (pas `window.confirm`) |
| Téléchargement | `fetch` avec le jeton, puis `URL.createObjectURL(blob)` et clic sur un lien temporaire (un lien direct ne porterait pas l'en-tête) |
| Usage | `412k ↓ · 96k ↑` ; ajout de `· ≈ 4,10 $` si la session fournit `cost_usd` |
| Tiroirs mobiles | Boutons `#btn-sidebar` et `#btn-panel` basculent la classe `open` ; un clic hors du tiroir le ferme |

## États à couvrir

| État | Chat | Saisie | Panneau |
|---|---|---|---|
| Connexion requise | Carte centrée : champ mot de passe + bouton « Entrer » ; message d'erreur sous le champ | — | — |
| Aucun projet | Message d'accueil + invitation à créer un projet | Désactivée | Vide |
| `discovery` | Conversation | Active, « Votre réponse… » | Étape 1 courante ; niveau si connu |
| Flux en cours | Message avec curseur | Désactivée | — |
| `building` | Note de lancement visible | Désactivée, « Construction en cours… » | Étape 2 courante ; fichiers et journal en direct |
| `done` | Message de fin | Active, « Demander une modification du dossier… » | Étape 3 ; boutons Télécharger et Reprendre l'entretien |
| `error` | Dernier état | Désactivée | Étape 2 en `failed` ; encart `.alert` avec `error` ; bouton « Reprendre la construction » |
| Erreur réseau | Toast « Connexion perdue, nouvel essai… » ; l'interrogation continue | — | — |

## Accessibilité

- Navigation complète au clavier ; focus visible (`:focus-visible` déjà défini).
- `aria-live="polite"` sur le journal et sur les toasts ; pas sur le chat en flux (trop bavard) : annoncer « Réponse reçue » en fin de tour.
- Boutons à icône avec `aria-label`.
- `prefers-reduced-motion` respecté (déjà dans le CSS).
