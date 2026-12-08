# harness/ — pilotage de la campagne « agent-fde »

Ce dossier pilote l'exécution en boucle autonome d'une campagne sur agent-fde.
Outillage, pas produit : il se retire (ou se réamorce) une fois le travail fini.

Le **moteur** est décrit dans `MANUAL.md` ; ce fichier ne décrit que **cette
campagne**.

## ⚠ Les quatre règles absolues — avant toute modification du harness

1. **GÉNÉRICITÉ** — aucune modification ne doit rendre le harness dépendant du
   projet. Le moteur et les gabarits ne nomment jamais agent-fde, ni ses
   outils de build, ni ses chemins. Tout ce qui est spécifique va dans
   `project.sh` ou dans la campagne.
2. **PORTABILITÉ** — toute modification doit rester valable sous Windows
   (Git Bash), macOS (bash 3.2, outils BSD) et Linux (GNU).
3. **SOURCE UNIQUE** — le moteur ne se corrige **qu'à sa source**. Si
   `ENGINE.manifest` existe ici, cette installation est une **copie** : y
   corriger le moteur perd le changement au prochain portage et le fait diverger
   en silence de tous les autres projets. Le manifeste nomme la source. Un
   défaut du moteur constaté ici se **signale dans `BUGS.md`**, il ne se corrige
   pas sur place.
<!-- # lint-ignore-begin : la règle 4 DOIT nommer le dépôt du moteur — c'est son adresse de remontée, pas une dépendance au projet hôte. -->
4. **REMONTÉE** — tout défaut, échec, erreur ou comportement inattendu **du
   moteur** (pas du projet) ouvre une **issue GitHub sur MicheHak/harness-loop**, tout
   de suite, avant même de chercher à le corriger. Ce dépôt est public : l'issue
   décrit le défaut du moteur, jamais ce projet (ni nom, ni code, ni donnée). `BUGS.md` porte la dette du
   PROJET ; l'issue porte le défaut DU MOTEUR — les deux ne se remplacent pas.
   C'est ce qui referme la boucle : chaque campagne, sur n'importe quel projet,
   améliore le moteur de la suivante.
<!-- # lint-ignore-end -->

Vérifiées par `./harness/lint.sh` (banc et préflight). Exception : entre
`# lint-ignore-begin : <raison>` et `# lint-ignore-end`.

**Après toute modification du moteur : `./harness/selftest.sh`.**

## Les fichiers

| Fichier | Rôle | Qui écrit |
|---|---|---|
| `SPEC.md` | l'objectif GELÉ et ses critères d'acceptation | personne (empreinte vérifiée) |
| `TODO.md` | les tâches, ordonnées, à cocher | l'agent (coche, ajoute — ne supprime jamais) |
| `PROGRESS.md` | journal de bord, une ligne par tour | l'agent |
| `DECISIONS.md` | décisions d'architecture prises en route | l'agent |
| `BUGS.md` | défauts hors tâche + reste-à-faire humain | l'agent, et la boucle pour les sauvetages |
| `status.txt` | `IN_PROGRESS` ou `COMPLETE` (revendication, vérifiée par la boucle) | l'agent |
| `prompt.md` | la consigne envoyée à chaque tour | personne |
| `project.sh` | tout ce que le moteur sait du projet hôte | personne |
| `loop.sh`, `parallel.sh`, `digest.py`, `init.sh`, `lint.sh` | le moteur — **ne nomme aucun projet** | personne |
| `fake-agent.sh`, `selftest.sh`, `monitor-selftest.cjs` | banc de validation, sans quota | personne |
| `logs/` | traces de chaque tour (hors git) | la boucle |

## Lancer

```bash
./harness/loop.sh --check      # préflight seul
./harness/loop.sh --rescue     # sauver le travail d'une session coupée, SANS quota
./harness/loop.sh              # la campagne
MAX_TURNS=3 MAX_TOKENS=500000 MAX_WALL_MINUTES=90 ./harness/loop.sh
COLLAB_MODE=cross-review ./harness/loop.sh   # l'autre fournisseur examine (dual-review : les deux)
```

## Ce que cette campagne doit savoir

- Les specs sont dans `specs/` (gelées). Chaque tour = une étape `E<N>` de `TODO.md` = l'étape N de `specs/12-plan-de-realisation.md`.
- `make` n'est pas installé : exécuter le contenu des cibles (`.venv/bin/python -m pytest …`, `.venv/bin/ruff …`). Le Makefile de l'étape 0 reste un livrable.
- `harness/PROGRESS.md` = journal de campagne ; `PROGRESS.md` à la racine = livrable du produit (étape 0).
- Pas de clé API : étapes 0 à 9 au faux client. E10 à E12 attendent la clé (voir `BUGS.md`).
- Réseau limité à `ALLOWED_HOSTS` (PyPI, jsdelivr, Docker Hub) ; Docker en mode `agent`, dans ce dépôt seulement.

## Journal des sessions

<!-- Une entrée par session : ce qui a marché, ce qui a coûté un tour, ce
     qu'on a durci. -->
