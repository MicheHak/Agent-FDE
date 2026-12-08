# Le harness — une boucle d'agent autonome, portable

## Les quatre règles absolues

Elles priment sur tout le reste de ce document, et sur toute demande
d'évolution. Elles s'appliquent à **toute** modification du harness, par un
humain comme par un agent.

> **RÈGLE 1 — GÉNÉRICITÉ.** Aucune modification ne doit rendre le harness
> dépendant du projet hôte. Le moteur ne nomme jamais le projet, ses outils, ses
> chemins. Tout ce qui est spécifique vit dans `project.sh` et dans la campagne
> (`SPEC.md`, `TODO.md`, `prompt.md`, journaux).
>
> **RÈGLE 2 — PORTABILITÉ.** Toute modification doit rester valable sous
> **Windows** (Git Bash), **macOS** (bash 3.2, outils BSD) et **Linux** (GNU).
> Pas de construction bash 4, pas de drapeau GNU sans repli.
>
> **RÈGLE 3 — SOURCE UNIQUE.** Le moteur ne se corrige **qu'à sa source**. Une
> installation qui porte un `ENGINE.manifest` est une **copie** : un changement
> qui y est fait se perd au prochain portage et diverge en silence de tous les
> autres projets. Le manifeste nomme la source. Un défaut constaté dans une
> copie se **signale** (`BUGS.md`), il ne s'y corrige pas.
<!-- # lint-ignore-begin : la règle 4 DOIT nommer le dépôt du moteur — c'est son adresse de remontée, pas une dépendance au projet hôte. -->
>
> **RÈGLE 4 — REMONTÉE.** Tout défaut, échec, erreur ou comportement inattendu
> **du moteur** — pas du projet — ouvre une **issue GitHub sur MicheHak/harness-loop**,
> tout de suite, avant même de chercher à le corriger. Ce dépôt est **public** :
> l'issue décrit le défaut du moteur, jamais le projet hôte (ni nom, ni code, ni
> donnée). `BUGS.md` porte la dette
> **du projet** ; l'issue porte le défaut **du moteur** : les deux ne se
> remplacent pas. C'est ce qui referme la boucle — chaque campagne, sur
> n'importe quel projet, améliore le moteur de la suivante. Un défaut corrigé
> sans issue n'existe que dans la tête de celui qui l'a vu, et le prochain
> portage le redécouvre.
<!-- # lint-ignore-end -->

Elles ne tiennent pas par la bonne volonté — trois violations ont été commises
le jour même où les deux premières ont été écrites, et la troisième est née
d'une correction faite dans un projet, portée à la main, puis oubliée avant
d'être commitée : le clone suivant reproduisait le bug à l'identique. Elles sont
donc **vérifiées mécaniquement** :

```bash
./harness/lint.sh        # 0 = conforme, 1 = violation (dit laquelle, et où)
```

`selftest.sh` le joue en premier et **échoue** si le harness n'est plus conforme ;
`loop.sh --check` le joue aussi et **prévient** (sans bloquer une campagne pour
un manquement cosmétique). Le banc vérifie en outre que le linter *sait
échouer* : il lui injecte chaque violation, une par une.

Quand un besoin semble exiger de toucher au moteur, c'est neuf fois sur dix un
réglage manquant dans `project.sh`. Ajouter un réglage est conforme ; nommer le
projet dans `loop.sh` ne l'est pas. Une exception se déclare en clair, dans le
fichier, entre `# lint-ignore-begin : <raison>` et `# lint-ignore-end` — jamais
en silence.

---

Un agent traite **une tâche par tour**, puis s'arrête. La boucle vérifie ce
qu'il a fait, décide si le tour compte, et relance. L'agent n'a aucune mémoire :
tout ce qu'il sait vient des fichiers du dossier — ce qui rend chaque tour
reproductible et chaque dérive détectable.

Le moteur accepte deux fournisseurs sans changer la campagne : `AGENT_PROVIDER`
vaut `auto` (défaut), `claude` ou `codex`. En mode `auto`, le nom de
`AGENT_BIN` choisit l'adaptateur. Claude conserve son protocole
`--output-format stream-json`; Codex passe par `codex exec --json`, puis les
deux flux sont ramenés au même bilan par `digest.py`. Changer seulement le
binaire ne suffit pas : les options, la reprise et les événements terminaux des
deux CLI sont différents, et l'adaptateur est précisément la frontière qui les
traduit. L'adaptateur Codex fixe aussi `approval_policy="never"` afin qu'une
exécution autonome ne reste pas suspendue à une demande d'autorisation.

La collaboration se règle avec `COLLAB_MODE` :

- `solo` (défaut compatible) : rédaction et examen utilisent le fournisseur
  principal, dans deux contextes distincts ;
- `cross-review` : l'IA depuis laquelle l'utilisateur lance le harness rédige,
  l'autre fournisseur examine chaque tour ;
- `dual-review` : l'autre fournisseur puis le fournisseur principal examinent
  tous les deux le tour, et leurs retouches sont réunies avant correction.

Le processus ne peut pas deviner fiablement quelle interface conversationnelle
l'a lancé. La commande de lancement doit donc fixer le rôle principal avec
`AGENT_PROVIDER` et `AGENT_BIN`; `REVIEW_PROVIDER=other` choisit automatiquement
l'autre fournisseur. Exemples : depuis Codex, `AGENT_PROVIDER=codex
AGENT_BIN=codex COLLAB_MODE=cross-review`; depuis Claude, inverser les deux
premières valeurs. `CLAUDE_BIN`, `CODEX_BIN` ou `REVIEW_AGENT_BIN` permettent de
nommer un exécutable installé ailleurs. Un mode croisé sans second CLI refuse de
démarrer explicitement. `CLAUDE_REVIEW_MODEL` et `CODEX_REVIEW_MODEL` permettent
de choisir deux modèles compatibles en `dual-review`; `AUDIT_MODEL` reste le
repli commun pour les campagnes existantes.

Dans `init.sh`, les exemples Markdown du heredoc qui génère `project.sh` sont
échappés : leurs backticks doivent rester du texte dans le fichier produit et
ne doivent jamais être exécutés comme des substitutions de commande.

Le moteur (`loop.sh`, `digest.py`, `init.sh`) **ne nomme aucun projet**. Tout ce
qui est spécifique vit dans `project.sh` (commandes, fichiers gelés, denylist) et
dans la campagne (`SPEC.md`, `TODO.md`, `prompt.md`).

## Porter le harness sur un projet

### 1. Exporter un kit — `init.sh --export`

```bash
./harness/init.sh --export /chemin/du/kit
```

C'est **la** façon de sortir le moteur d'ici. Le kit contient la liste `ENGINE_FILES` d'`init.sh` — `loop.sh`, `parallel.sh`,
`digest.py`, `report.py`, `report-test.py`, `init.sh`, `lint.sh`, `fake-agent.sh`, `selftest.sh`,
`regression-tests.sh`, `monitor-selftest.cjs`, `monitor-server.py`,
`monitor-server-test.py`, `harness-monitor.html`, `README.md`, `MANUAL.md`,
`PORTAGE.md`, `LICENSE`, `VERSION`, `.gitattributes` — et les dossiers
`templates/`, `ci/` et `assets/` — bits exécutables posés, version tamponnée du sha court
du commit source. Il ne contient **jamais** `SPEC.md`, `TODO.md`, `PROGRESS.md`,
`DECISIONS.md`, `BUGS.md`, `CLAUDE.md`, `prompt.md`, `project.sh`, `status.txt`,
`LESSONS.md` ni `logs/`.

La même commande a **deux usages**, et dit lequel elle vient de traiter :

| La cible… | Ce qu'il fait |
|---|---|
| est vierge | **kit neuf** : le moteur seul, aucune campagne |
| contient déjà un harness | **mise à jour** : remplace les fichiers du moteur, ne touche **jamais** `project.sh`, la campagne ni `logs/` |

Le second usage est le chemin de mise à jour d'un projet déjà branché — là où
un re-copier-coller du dossier écraserait ses réglages et sa campagne. Il se
lance **depuis le kit**, jamais depuis le harness à mettre à jour (`--export`
refuse d'écrire sur sa propre source, ou dans un sous-dossier de celle-ci) :

```bash
bash /chemin/du/kit/init.sh --export /projet/harness
```

Dans un projet déjà branché, `/harness-update` déroule cette séquence en entier :
il arrête une boucle en cours et sauve son tour, commite l'état comme point de
retour, tire la source dont l'adresse est inscrite dans `ENGINE.manifest`,
exporte, puis vérifie par `lint.sh`, `selftest.sh` et le préflight. Il rattrape
surtout les quatre choses que `--export` **ne fait pas** : installer une
commande NOUVELLE dans `.claude/commands/` (un fichier déjà présent y est
toujours conservé), et rappeler que `prompt.md`, `project.sh` et le `CLAUDE.md`
du harness sont gardés — donc possiblement en retard d'un réglage sur le moteur
qui vient d'arriver.

> **Une campagne d'avant la v1.7.0 tourne telle quelle.** Son `project.sh` ne
> connaît aucun réglage `AUDIT` : les défauts s'appliquent, et son `prompt.md`
> n'a pas besoin d'être réécrit — la consigne d'un tour de correction se suffit
> à elle-même (le banc le vérifie : `examen-campagne-ancienne`). La seule chose
> qui change sans être demandée, c'est la **facture** : l'examen lance un second
> agent après chaque tour. Le préflight l'annonce à chaque démarrage, et
> `AUDIT=0` rend exactement le comportement d'avant.

### 2. Installer dans le projet d'accueil

```bash
mkdir -p /projet/harness && cp -r /chemin/du/kit/. /projet/harness/
cd /projet && ./harness/init.sh --name "nom de la campagne"
```

Copier le dossier entier au lieu d'un kit marche aussi, mais il embarque
`SPEC.md`, `TODO.md`, `PROGRESS.md`, `project.sh` et les logs de l'autre projet.
`init.sh` le détecte et **refuse** plutôt que de laisser le nouveau projet
hériter en silence des tâches d'un autre — il donne alors les façons de repartir
propre. C'est ce qui a réellement coûté une demi-heure de rétro-ingénierie sur
un portage : `PROTECTED_FILES` pointait un document qui n'existait pas dans le
dépôt d'accueil, et le préflight refusait de démarrer sur ce seul motif.

Ce qu'il compare est un **marqueur dédié**, `harness/.project-id`, posé à
l'installation et jamais exporté. Surtout pas `PROJECT_NAME`, qui est un
**libellé** — le nom affiché dans la bannière, que l'on renomme précisément pour
nommer sa campagne, et qui diffère donc *systématiquement* du nom du dossier dans
un `git worktree`, la topologie que ce manuel recommande deux sections plus bas.
Les confondre faisait refuser `init.sh` sur des campagnes parfaitement saines, en
ne proposant que des issues destructrices : qui venait réinstaller une commande y
perdait sa campagne. Une installation antérieure au marqueur l'adopte au premier
`init.sh` ; entre-temps elle ne reçoit qu'un avertissement, jamais un refus.

### Rafraîchir les seules commandes — `init.sh --commands-only`

```bash
./harness/init.sh --commands-only
```

Régénère `.claude/commands/` depuis `templates/commands/` — celles qui manquent
**et** celles qui existent déjà. Ce sont des artefacts du moteur, sans contenu de
campagne : seul `@@HARNESS@@` y est substitué, rien ne s'y perd. Le mode ne lit ni
n'écrit aucun fichier de campagne et n'exige même pas un dépôt git. C'est la
façon de rafraîchir les commandes après une mise à jour du moteur (`init.sh` nu
n'installe que celles qui manquent), et la seule issue non destructrice quand la
détection ci-dessus refuse de démarrer.

`init.sh` détecte la pile (dotnet, node, python, go, rust, maven, gradle, make,
**flutter**, **dart**, **php**), écrit `project.sh` avec des valeurs proposées,
dépose une campagne vierge à partir de `templates/`, et installe les commandes
Claude Code dans `.claude/commands/` — un dossier que la plupart des dépôts
n'ont pas, et sans lequel aucune des neuf commandes n'existe. Il n'écrase rien
sans `--force`.

Il cherche aussi, **dans les sous-dossiers et à toute profondeur**, les
signatures d'autres piles (`apps/api/package.json`, `apps/mobile/pubspec.yaml`…)
et écrit son avertissement dans le `project.sh` généré **et** dans sa sortie
finale, composition à l'appui. Voir *Le piège du dépôt polyglotte*, plus bas.

### 3. Dérouler `PORTAGE.md`

`PORTAGE.md` est le mode d'emploi d'intégration, écrit comme un **prompt à
donner tel quel** à un agent dans le projet d'accueil : garde-fou anti-double-
intégration, purge, réglage de `project.sh` avec obligation de preuve pour
chacun, chasse à la seconde suite, `CLAUDE.md` réécrit, les trois vérifications,
les questions à poser à l'humain, et un rapport final des garde-fous actifs et
inactifs.

Restent trois choses à écrire à la main — ce sont elles, le vrai travail :

1. **`SPEC.md`** — l'objectif gelé. Ses critères doivent être vérifiables par une
   commande, pas par un jugement. Il est gelé par empreinte : si l'agent le
   réécrit, la campagne s'arrête (code 2).
2. **`TODO.md`** — les tâches, ordonnées. Une par tour, autoportante, prouvée par
   un test qui échoue sans elle. Ce qui ne rentre pas dans ce moule va dans
   `BUGS.md`.
3. **`project.sh`** — relire `TEST_CMD`, `COLLECT_PATTERN` et surtout
   `DISALLOWED`.

Puis `./harness/loop.sh --check` (préflight : il affiche la **version du moteur**
et le nombre de tests découverts) et `./harness/loop.sh`.

> **La version.** `VERSION` est un semver bumpé à la main, affiché par `init.sh`
> et par `loop.sh --check`. Exporté depuis un dépôt git, le kit y joint le sha
> court du commit source (`1.0.0+g1a2b3c4`, suffixé `.sale` si la source avait
> des modifications non commitées) : six mois plus tard, c'est la seule façon de
> savoir quel moteur tourne dans un projet donné, et si un garde-fou lu ailleurs
> existe bien sur place.

### Les trois réglages qui demandent du soin

| Réglage | Pourquoi il est délicat |
|---|---|
| `COLLECT_CMD` + `COLLECT_PATTERN` | ils comptent les tests, et le garde-fou anti-triche le plus important est « ce compte ne descend jamais ». Une ligne retenue par le motif doit valoir **exactement un test** : un motif trop large compte les lignes de build (compte gonflé, faux positifs à chaque tour sans rebuild), un motif trop étroit rend 0 et **désactive** le garde-fou. Vérifier le compte à la main ; la boucle prévient s'il tombe à 0. Quand lister proprement exige une compilation d'une minute, un `grep` sur les fichiers de test est un compteur suffisant : ce qu'on veut détecter, c'est une suppression. |
| `DISALLOWED` | l'agent tourne en `--dangerously-skip-permissions` : le refus nominal est la **seule** barrière (une allowlist ne fait que pré-approuver, elle n'interdit rien). Cette liste dépend de la **machine** autant que du projet — les serveurs MCP branchés ici ne sont pas ceux d'ailleurs. La revoir avec `claude mcp list` à chaque portage. |
| `TEST_PATHS_RE` | sert à trois choses : savoir quand recompter les tests, retrancher les chemins de test du signal `SANS-TEST`, et **refuser un sauvetage automatique quand un fichier de test a été supprimé**. Un motif qui ne correspond pas à l'arborescence réelle rend ce dernier garde-fou muet. |

Un quatrième, moins délicat mais plus cher : **`MODEL`**. Laissé vide, c'est le
défaut du CLI qui décide — un choix que personne n'a fait, alors que c'est le
premier levier de coût d'une campagne (mesuré : 5,9 $ le tour sur le modèle le
plus capable, sur des dizaines de tours). `init.sh` l'écrit désormais dans le
`project.sh` généré, à côté des autres réglages : le régler là plutôt qu'à
chaque lancement évite qu'une session lancée à la hâte reparte sur autre chose
que les précédentes.

### Le piège du dépôt polyglotte

Le harness n'a **qu'un** `TEST_CMD`. Sur un dépôt qui héberge deux suites — un
`flutter test` et un `mocha`, un `dotnet test` et un `pytest` — un `TEST_CMD`
mono-suite valide des tours qui cassent l'autre moitié du dépôt, **en silence** :
la boucle ne joue que ce qu'on lui a donné, et rien ne lui dit qu'il manque
quelque chose. C'est le défaut de portage le plus grave, et il est générique.

`init.sh` le signale désormais. La parade est de **composer** :

```bash
TEST_CMD="<suite 1> && ( cd <chemin> && <suite 2> )"
COLLECT_CMD="{ <collect 1> ; <collect 2> ; }"
TEST_PATHS_RE="<motif 1>|<motif 2>"
CODE_PATHS_RE="<motif 1>|<motif 2>"
```

Le `&&` chaîne les codes de sortie : rouge d'un côté ou de l'autre, `TEST_CMD`
rougit. `COLLECT_PATTERN`, lui, doit retenir **une ligne par test des deux
sorties** — un motif calibré sur la première suite peut ne rien retenir de la
seconde, et le compte serait celui d'une seule. `loop.sh --check` l'affiche : il
doit valoir la **somme**. Le banc éprouve les trois points (`selftest.sh
polyglotte`), et son dernier cas montre le défaut lui-même : le même dépôt avec
un `TEST_CMD` mono-suite laisse passer la régression sans un mot.

### Dépendances

`git`, `bash`, et les coreutils usuels. Testé sous **Git Bash (Windows)**,
**macOS** (y compris bash 3.2, sans Homebrew) et **Linux**. Les divergences sont
absorbées par le moteur : `sha256sum` ou `shasum`, `timeout` ou `gtimeout` (ou
aucun — le tour tourne alors sans borne), `python3` ou `python` (sans lui, les
traces restent brutes — **et** `MAX_COST` refuse de démarrer, l'examen se coupe
en le disant : les deux lisent le digest, et sans lui le coût valait 0 et le
rapport d'examen était vide. Le préflight l'exécute vraiment, `command -v` ne
suffisait pas face à l'alias du Store sous Windows). `STOP_APP=true` s'il n'y a
pas d'application à arrêter : c'est la seule dépendance potentielle à
PowerShell.

## Ce que la boucle garantit

- **L'objectif ne bouge pas** : `PROTECTED_FILES` est gelé par empreinte (code 2),
  et l'empreinte est **scellée sur disque** à la première session
  (`logs/gel.sha`) : un SPEC réécrit et commité *entre* deux sessions est refusé
  au démarrage — c'était la seule fenêtre où le gel ne tenait pas (l'empreinte
  ne vivait qu'en mémoire jusqu'à la v1.9.0). Le sceau porte la campagne et la
  liste des fichiers : `/new-harness-campaign` re-scelle de lui-même, une liste
  retouchée aussi ; un changement voulu sur le même objectif : `rm logs/gel.sha`.
  Le code 2 nomme la restauration exacte (`git checkout <sha d'avant le tour>
  -- <fichier>`), valable que le tour ait commité la réécriture ou non.
- **La branche ne change pas sous la boucle** (code 12) : celle du démarrage est
  comparée en tête de chaque tour et au retour de l'agent, avant toute
  vérification ou commit. Un seul `HEAD` par répertoire : une autre session qui
  bascule de branche dans le même dossier faisait commiter la boucle ailleurs
  sans un mot. La règle d'usage que ce garde-fou rend visible : **un `git
  worktree` par campagne**, chacun sa branche (voir les pièges en fin de page).
- **Le nombre de tests ne descend jamais** (code 3) ; les tâches ne s'effacent
  pas, elles se cochent (code 4).
  - **Une baisse PRESCRITE se déclare** sur la ligne de la tâche, dans
    `TODO.md` : `- [ ] **[T5]** retirer le composant abrogé [tests:-29]`. La
    baisse passe alors jusqu'à 29 tests pour cette tâche (tours de correction
    compris), dite en clair et tracée dans `turns.tsv` (`TESTS-DROP`) ; l'examen
    reste juge du reste. La déclaration se lit sur la **case de la tâche**
    (celle dont c'est le premier identifiant), dans le TODO du **début de
    session** : un agent ne s'accorde pas en cours de route le droit de
    supprimer des tests. Et comme `TODO.md` s'écrit à chaque tour, un tour qui
    AJOUTE ou modifie un `[tests:-N]` — sur n'importe quelle tâche — arrête la
    session (code 4) : sans ça, la session suivante le lirait comme une
    déclaration humaine. Déclarer est un geste humain, entre deux sessions.
  - **…entre deux sessions aussi.** Le dernier compte vérifié est gardé dans
    `logs/tests.count`. Relancer après un code 3 réarmait le garde-fou sur le
    compte réduit, sans un mot — la même sortie pour une triche que pour une
    suppression voulue. Une baisse au démarrage arrête désormais en code 3, et
    s'accepte **explicitement** : `echo <nouveau compte> > harness/logs/tests.count`.
  - **L'examen n'est pas perdu.** Un arrêt en code 3 sur un tour déjà commité
    laisse `logs/audit-owed` ; la relance rejoue cet examen **avant** le premier
    tour, et ses retouches éventuelles font de ce tour un tour de correction —
    même sur une campagne déjà COMPLETE, qui repasse alors `IN_PROGRESS`.
- **…y compris à la reprise d'une session.** Un chantier ouvert (tour coupé)
  qui touche un fichier gelé, retire une case de `TODO.md` ou supprime un test
  n'est **jamais** sauvé par la boucle : elle refuse de démarrer, avec le code
  du garde-fou concerné, et c'est l'humain qui tranche (`git checkout --`, ou
  commit délibéré). Avant la v1.8.0, le sauvetage de reprise était joué avant le
  calcul des bases : un SPEC réécrit ou un TODO amputé devenait la référence, et
  un test supprimé entrait dans le compte de départ — les trois garde-fous se
  contournaient à chaque frontière de session (`selftest.sh reprise`).
- **La suite est rejouée après chaque tour qui a modifié le dépôt** — jamais sur
  la parole de l'agent. Rouge deux tours de suite ⇒ arrêt (code 11), avec un
  tour de grâce pour réparer. Sa sortie est **gardée** dans
  `logs/verify-N-<session>.log`, que le code 11 nomme : un « rouge deux fois »
  sans le pourquoi obligeait à rejouer `TEST_CMD` à la main.
- **Un vert s'ATTESTE.** Le shell qui exécute `TEST_CMD` écrit lui-même son code
  de fin (trap `EXIT`) ; un code 0 vu par le parent sans cette attestation est
  refusé. Un shell tué par HUP, INT ou TERM n'atteste jamais : bash déroulerait
  sinon son trap `EXIT` avec le code de la commande précédente, souvent 0. Sous Windows, un shell de vérification tué de l'extérieur a été
  rapporté en 0, et un `--rescue` avait commité « tests green » sur une suite
  interrompue en plein rouge. Conséquence pour `TEST_CMD` : **ne pas y remplacer
  le trap `EXIT` puis finir par `exit`, ni y employer `exec`** — la fin ne serait
  plus attestée, et la suite lue rouge (le préflight prévient pour `exec` et
  pour un `trap … EXIT`, le journal de vérification le dit).
- **Un arbre « sale », c'est un CONTENU qui diffère**, jamais une date : l'index
  est rafraîchi avant de juger. Un fichier réécrit à l'identique (sortie de build
  régénérée, mutation restaurée) ne déclenche plus ni sauvetage, ni écart de
  verdict d'examen. Et un sauvetage dont la vérification a elle-même nettoyé
  l'arbre le dit (« nothing to rescue ») au lieu de compter un commit « échoué ».
- **Chaque tour est EXAMINÉ par un second agent** (voir la section dédiée) :
  contexte minimal, lecture seule, verdict `CLEAN` ou liste de retouches. Les
  retouches deviennent la tâche du tour suivant, et l'on assèche jusqu'à ce que
  ce soit propre. C'est la seule garantie qui porte sur le **contenu** du
  travail ; tout le reste vérifie qu'on n'a rien cassé.
- **Trois façons d'arrêter, un signal.** `--pause` finit le tour, le vérifie et
  le sauvegarde (code 0). `--stop` laisse l'agent en cours finir puis sort en
  130 sans vérifier (demande par fichier `.lock/stop`, lue aux points de
  contrôle ; `--rescue` sauve). `--stop-now`, Ctrl-C et TERM interrompent
  l'agent tout de suite (130), verrou rendu, examen en attente consigné. Un
  arrêt de processus que la boucle n'a pas pu confirmer sort en 18 et bloque
  toute reprise jusqu'à `--confirm-stopped`.
  Avant la v1.8.0, le trap ne faisait que
  rendre le verrou et la boucle **continuait** — tour suivant lancé, facturé,
  sans verrou (`selftest.sh signal`).
  Deux détails d'implémentation portent tout cela, et la 2.1.1 les a corrigés :
  l'arbre de processus est signalé **du parent vers les feuilles**, jamais
  l'inverse — tuer la feuille d'abord *réveille* le script visé, qui lance sa
  commande suivante et finit son tour pendant la seconde que `process_gone`
  passe à constater la mort de la feuille (mesuré : 1030 ms, l'agent va au bout
  à tous les coups). Et le trap de sortie **désarme INT/TERM en entrant** : le
  TERM que `--stop-now` envoie au chef juste après avoir tué l'agent tombait
  autrement au milieu du ménage, et bash ne rejoue pas un trap EXIT déjà en
  cours — `.lock` restait en place et la session suivante refusait de démarrer.
- **Un `--stop` qui laisse une case cochée le CONSIGNE.** `--stop` sort sans
  vérifier le tour : c'est documenté et voulu. Le piège est ailleurs — si
  l'agent a commité ET coché sa case dans les secondes qui précèdent, l'état
  qu'il laisse est **indiscernable d'un état sain**. `--rescue` ne rattrape
  rien (l'arbre est propre, c'est l'agent qui a commité), `reprise_guard` non
  plus (il garde les fichiers gelés et les lignes effacées, pas les cases
  cochées sans preuve), et la session suivante reprend à la tâche d'après sans
  jamais y revenir : la tâche a traversé sans la vérification ni l'examen, les
  deux garanties qui font la valeur du harness. Vécu — onze minutes de tour, un
  commit, et zéro ligne dans `turns.tsv`. Depuis la 2.3.0, tout `--stop` écrit
  sa ligne d'arrêt dans `turns.tsv` (`stop=avant-verification task=… sha=…`), et
  le cas « arbre propre, case cochée » ajoute une entrée dans `BUGS.md` — la
  file d'action de l'humain — plus un marqueur `logs/stop-unverified` que le
  préflight redit à **chaque** démarrage, jusqu'à ce que quelqu'un relise le
  commit ou décoche la tâche. Arbre sale, il n'y a pas de dette : `--rescue`
  fait son travail, et rien ne crie.
- **Le verrou dit qui le tient** : `.lock/info` porte le PID du chef (et le PID
  Windows s'il existe), la branche, l'heure, la session. `loop.sh --stop` lit ce
  PID et dépose une demande d'arrêt (`.lock/stop`), lue par la boucle à
  ses points de contrôle — plus d'archéologie de `ps`, où les sous-shells de
  `loop.sh` portent la même ligne de commande et où un filtre finit par se tuer
  lui-même. Un verrou orphelin (PID mort) est décrit tel quel au lancement et se
  lève par `--stop`. Le `mkdir` reste l'exclusion mutuelle : le PID est écrit
  *dedans*, il ne le remplace pas.
- **Une campagne déjà close ne relance pas d'agent** : `COMPLETE` inscrit et
  tout coché ⇒ la boucle rejoue la suite et sort en 0 sans lancer un tour qui
  n'aurait rien à faire (et facturerait). Suite rouge ⇒ le `COMPLETE` est faux,
  la campagne repasse en cours et le premier tour répare.
- **Aucun travail n'est jamais laissé non commité** : un arbre sale déclenche le
  *sauvetage* (tests joués ; verts ⇒ la boucle commite elle-même, et inscrit
  dans `BUGS.md` la dette de relecture — un commit dont personne n'a relu la
  tâche). Les cases que ce chantier avait **cochées sont décochées** par la
  boucle (le compte ne bouge pas) : le tour suivant vérifie la tâche sur pièces
  et la coche lui-même. Jusqu'à la v1.9.0 la case restait cochée et le tour
  suivant passait à la tâche d'après.
- **Une erreur transitoire de l'API ne consomme pas de tour** : rejeu avec
  backoff, hors comptabilité.
- **Un agent coupé par son plafond d'outils est repris** (`--resume`, contexte
  intact), pas relancé de zéro.
- **Les ressources sont bornées** en fin de tour, sur un arbre propre.
  `MAX_COST` borne les dollars quand le CLI en publie un coût fiable ;
  `MAX_TOKENS` borne les jetons cumulés (entrée, cache de Claude compris, + sortie,
  examens compris), et
  `MAX_WALL_MINUTES` borne la durée de la session. Une limite demandée dont la
  mesure n'est pas publiée arrête la session en le disant au lieu de compter
  silencieusement zéro. Sous un abonnement Codex, les dollars ne sont pas une
  mesure par tour : utiliser `MAX_TOKENS`, `MAX_WALL_MINUTES` et `MAX_TURNS`.
  Les trois limites sont vérifiées après le sauvetage et la vérification du
  tour : aucune ne sacrifie le travail en cours.
- **La facture est bornée** (`MAX_COST`), vérifiée en fin de tour sur un arbre
  propre : l'arrêt ne perd jamais de travail. Une revendication `COMPLETE` se
  certifie AVANT cet arrêt — la vérification ne coûte aucun token, et sortir en
  code 10 sur une campagne finie obligeait à repayer une session pour rien.
  Le plafond se **modifie à chaud** : `echo 80 > harness/logs/MAX_COST` (idem
  `MAX_TURNS`) est lu en tête du tour suivant, appliqué, puis consommé — plus
  besoin d'arrêter et relancer à deux tâches de la fin.
- **Une vérification rouge se rejoue une fois** (`VERIFY_RETRIES`, défaut 1,
  0 = coupé) : un flake d'environnement (worker zombie, verrou résiduel) ne
  survit pas à deux runs, une vraie régression échoue les deux. Le « rouge
  puis vert » est signalé (tag `FLAKE`, supervision + `turns.tsv`) — c'est un
  signal de santé de la suite. Le rejeu est **intégral** : `TEST_CMD` est
  opaque, la boucle n'en connaît le code qu'à la fin, et ne lit jamais son
  journal pour deviner un échec définitif. Une suite longue (plusieurs minutes,
  bout-en-bout) qui échoue pour de vrai coûte donc deux passes complètes avant
  le verdict — la supervision l'annonce (politique de rejeu, durée du run rouge, rejeux
  restants). Pour une telle suite : `VERIFY_RETRIES=0` dans `project.sh`, et
  configurer le **runner du projet en fail-fast** (arrêt au premier échec, et
  ses propres rejeux par test s'il en faut) — c'est lui, pas le moteur, qui
  peut couper une passe au premier test rouge. La vérification complète avant
  commit et l'attestation de fin restent inchangées. Avant chaque run : `STOP_APP` puis
  `project_preverify()` de `project.sh`, les crochets d'assainissement du
  projet (best-effort).
- **`--archive-done`** déplace les lots (`## `) intégralement cochés de
  `TODO.md` vers `TODO-archive.md` — chaque tour repaie la lecture du TODO, et
  les cases cochées d'une campagne enchaînée sont de l'histoire. Entre deux
  sessions seulement (le verrou l'interdit pendant), et jamais au prix d'une
  case perdue (total vérifié avant écriture).
- **Le poids du chemin de lecture est surveillé** : consigne + campagne
  (`SPEC`, `PROGRESS`, `DECISIONS`, `TODO`) + `CLAUDE.md` sont pesés à chaque
  tour ; au-delà de `CONTEXT_BUDGET` (60 Ko par défaut, 0 = coupé), la boucle
  nomme les fichiers à résumer. Signal, jamais blocage — des journaux qui
  enflent renchérissent et dégradent chaque tour suivant, et les règles
  « journaux maigres » de la consigne ne se vérifient pas toutes seules.
  `DECISIONS.md` en fait partie depuis la v1.5.0 : la consigne ne l'impose pas
  explicitement, mais un fichier dont la raison d'être est « qu'un tour suivant
  ne défasse pas un choix délibéré » n'a d'effet que relu — mesuré à 45 Ko sur
  une campagne de 39 tours, plus lourd que `TODO.md`, et jusque-là invisible.
- **3 tours sans commit ⇒ arrêt** (code 5). `COMPLETE` est re-vérifié par la
  boucle — suite rejouée **et** toutes les cases de `TODO.md` cochées : une
  revendication fausse est rejetée. Le « tout coché » reposait sur la parole de
  l'agent jusqu'à la v1.8.0 : une sous-tâche ajoutée non faite plus un `COMPLETE`
  fermait la campagne en code 0.
- **La publication est refusée mécaniquement** : `DISALLOWED_PATTERNS`
  (motifs à espaces séparés par `|`, ex. `Bash(git push:*)`) complète
  `DISALLOWED` — la consigne interdit de publier, la denylist le REFUSE.
- **Chaque tour connaît sa tâche** : l'identifiant part dans `turns.tsv`
  (`task=B08` — coût par tâche, mapping exact du tableau de bord), et un tag
  `[model:…]` sur la ligne de tâche choisit le modèle de CE tour — les tâches
  mécaniques ne paient pas le tarif des tâches dures.
- **Quota épuisé ≠ plantage** : un 429 / « usage limit » sur le stderr du tour
  déclenche des attentes longues (`QUOTA_RETRY_WAIT`, 30 min ×
  `QUOTA_RETRY_MAX` 12) au lieu du code 7 — la fenêtre se rouvre toute seule,
  la session de nuit survit. La détection est INDÉPENDANTE de `TRANSIENT_RE`
  (un libellé sans code HTTP compte aussi), l'attente est tracée dans
  `turns.tsv` (`QUOTA`), et elle ne prélève RIEN sur le budget de rejeu des
  erreurs transitoires — celui-ci a son propre compteur.
- **Un comptage de tests en BAISSE se rejoue avant le verdict** : le run de
  découverte d'un vrai projet se tronque sous charge (suite verte, aucun test
  supprimé, et pourtant un arrêt code 3). Le meilleur de deux comptages fait
  foi ; une vraie suppression échoue aux deux.
- **Le préflight repère un `SPEC.md` d'une campagne précédente** (le TODO
  nomme sa campagne « … », le SPEC doit la nommer aussi) — vécu : une campagne
  entière jouée avec l'objectif gelé de la précédente.

Codes de sortie : 2 objectif réécrit · 3 tests supprimés · 4 tâches effacées ·
5 aucun commit · 6 limite de tours · 7 agent ou API en échec, ou deux tours
coupés par `TURN_TIMEOUT` (un code 124 rendu **bien avant** la borne n'est pas
le chien de garde : c'est le CLI mort en cours de tour, et le message le dit)
· 8 BOM perdu · 9 chantier rouge non commité deux
fois · 10 plafond de coût · 11 suite rouge deux tours · 12 branche changée sous
la boucle · 13 plafond de jetons ou mesure demandée indisponible · 14 durée de
session atteinte · 19 tâche déclarée bloquée (`BLOCKERS_SECTION`) · 21 clé
d'API écrite dans le dépôt (`PAID_API_TASKS`) · 22 examens manquants
(`REVIEW_UNAVAILABLE_MAX` indisponibles d'affilée, ou COMPLETE avec
`logs/review-missing` non vide) · 23 COMPLETE vérifié mais suite d'acceptation
cachée rouge (`ACCEPTANCE_CMD`) · 130 signal reçu. Les codes 2, 3 et 4 valent aussi au **démarrage**,
sur un chantier ouvert qui les concerne (le 2 aussi sur un objectif réécrit
*entre* deux sessions). Un arrêt en code 7 ne tombe qu'**après** le sauvetage
du tour : le travail d'un second tour coupé n'est plus laissé dans l'arbre.

Le préflight (`--check`) **scelle le compte de tests de départ** dans `SPEC.md`
quand le gabarit y a laissé « à mesurer (…) » — une fois, avant la première
session, commité si le fichier était propre. Une valeur mesurée par la machine
n'a plus à être recopiée par un humain ; un lancement normal ne touche pas
l'arbre et se contente de signaler le placeholder.

Le repère doit tenir sur **une seule ligne** : `grep` et `sed` sont orientés
ligne, donc « à mesurer » d'un côté et « (`… --check`) » de l'autre ne se
reconnaissent plus. Jusqu'à la 2.2.0 la fonction sortait alors **en silence** —
`--check` répondait « ✔ preflight ok » et la campagne partait avec son critère
d'acceptation n° 2 resté à l'état de gabarit, donc sans plancher au garde-fou
« the test count never decreases » (vécu deux fois). Le repli est
désormais annoncé, avec la marche à suivre ; sceller à travers un repli
demanderait de réécrire la mise en forme d'un objectif GELÉ, ce que le moteur
ne fait pas dans le dos de son auteur.

> Note : le code 9 n'est atteignable que si le garde-fou de comptage est
> désactivé (`COLLECT_CMD` vide). Partout ailleurs, le code 3 ou le code 11
> arrive avant — c'est vérifié par le banc, pas supposé.

## L'examen de chaque tour

Le harness savait refuser un tour **rouge**. Il ne savait pas refuser un tour
**vert et creux** : une moitié de tâche annoncée finie, un test qui passerait
aussi bien sans le code du tour, une valeur codée en dur pour satisfaire une
assertion. Rien de tout cela ne casse quoi que ce soit — donc rien ne le voyait,
jusqu'à la relecture humaine de fin de campagne, quand c'est le plus cher à
défaire.

Après chaque tour vérifié, la boucle lance donc un **second agent** :

- **à contexte minimal** — la ligne de tâche et le diff de la tâche, rien
  d'autre. Ni journal de bord, ni décisions, ni objectif — `PROGRESS.md` et
  `DECISIONS.md` sont **exclus du diff** lui-même, sinon le hunk « … — tests
  verts » du rédacteur arrivait sous les yeux de l'examinateur. Ce n'est pas
  une économie, c'est le fond de l'affaire : un examinateur qui a lu les mêmes
  fichiers que le rédacteur hérite de ses angles morts et signe tout ;
- **en lecture seule** — `Edit`, `Write` et les commandes git d'écriture lui
  sont refusés nominalement (la denylist est la seule barrière réelle sous
  `--dangerously-skip-permissions`), et la boucle **vérifie l'arbre après coup** :
  sans ce contrôle, le sauvetage du tour suivant commiterait le travail de
  l'examinateur sous le nom du rédacteur. Elle **rend** les modifications
  suivies non indexées ; un `CLEAN` établi sur un arbre altéré est alors
  **écarté** (et le journal dit « DISCARDED », pas « unreadable »), des `RETOUCHES`
  sont gardées — elles listent des défauts, elles n'approuvent rien. Un fichier
  réécrit à l'identique n'est pas une écriture. Une mutation de Git ou des
  fichiers non suivis provoquent un arrêt 17 ; aucun fichier n'est supprimé.
  Les sorties habituelles de la suite doivent être ignorées par Git. La
  consigne interdit toute écriture **même temporaire** : l'examen est une
  LECTURE (du diff, du dépôt, et au besoin un rejeu de la suite telle quelle),
  pas du test de mutation — c'est ce que son budget d'appels suppose ;
- **sur quatre questions** : la tâche annoncée est-elle faite (rien en moins,
  rien en trop) ; le test prouve-t-il quelque chose ; le code est-il juste ;
  y a-t-il triche. Le style, le nommage et les améliorations possibles ne sont
  pas des retouches — la consigne le lui dit, parce qu'un examinateur zélé fait
  repayer un tour entier pour une virgule.

Il termine par `AUDIT_VERDICT: CLEAN` ou `AUDIT_VERDICT: RETOUCHES <n>` suivi de
la liste. `digest.py --audit-verdict` ne lit le verdict que dans une réponse
terminale réussie (la ligne `result` de Claude, le DERNIER message de l'agent
pour Codex) ; le processus doit aussi sortir sans erreur. Dans ce texte, les
décorations markdown, les espaces et la ponctuation finale sont tolérés, mais il
faut exactement UNE ligne de verdict : deux lignes, même l'une décorée, sont une
contradiction et rendent l'examen indisponible ; `RETOUCHES 0` est refusé. Le
rapport est extrait intact par `digest.py --reponse`.

**Un examen coupé** par son plafond d'appels (`error_max_turns`) ou en erreur
garde un `RETOUCHES` déjà émis dans son dernier message
(`digest.py --audit-verdict-partial`) — jamais un `CLEAN`. L'asymétrie est
voulue : un CLEAN tronqué approuve un travail que l'examinateur n'a pas fini de
regarder ; des retouches tronquées sous-estiment au pire. Le coût de chaque
examen s'affiche sur sa ligne de verdict (`· 0.42 $`).

**L'assèchement.** Des retouches ⇒ le rapport devient la consigne du tour
suivant, qui ne prend **aucune nouvelle case** : la case reste cochée, c'est son
contenu qui est en cause. Le tour corrige, la boucle vérifie, l'examen
recommence — et l'examinateur de rang 2 reçoit le **dossier entier** : le diff
depuis le premier tour de la tâche et le rapport précédent, avec pour consigne
de trancher retouche par retouche (corrigée, contestée dans `PROGRESS.md`, ou
toujours due). Sans cela il ne voyait que le diff de la correction : retouche 1
corrigée, retouche 2 ignorée, `CLEAN` sur un diff propre. Jusqu'au `CLEAN`, ou
jusqu'à `AUDIT_MAX_ROUNDS` — au-delà, les retouches restantes sont consignées
dans `BUGS.md`, commitées, et la campagne avance : un examen sans fin ne rend
rien. **Une session qui se termine** (limite de tours, plafond de coût, arrêt,
signal) avec des retouches en attente les consigne de la même façon : elles ne
vivaient qu'en mémoire, et une session courte finissait sur une case cochée
dont personne ne savait plus qu'elle avait été refusée. Une revendication
`COMPLETE` est **refusée** tant qu'un examen attend ses retouches.

**L'indicateur.** Ce que chaque tâche a coûté d'examens et combien de retouches
y ont été trouvées, tour par tour :

```
⚠ REVIEW of B08: 4 fix(es) — review 1/3, fixes 4; the next turn fixes them
✔ REVIEW of B08: CLEAN — 3 review(s), fixes 4→2→0
```

Trois destinations, parce qu'il y a trois lecteurs : la console et `loop.log`
pour qui regarde tourner, `logs/audit.tsv` pour la reprise après coup (une ligne
par examen : tâche, rang, retouches, verdict, coût), et `logs/turns.tsv` pour le
tableau de bord — qui pose la série sur l'infobulle du ticket et souligne les
tickets qui n'y sont pas passés du premier coup.

| Réglage | Défaut | Ce qu'il fait |
|---|---|---|
| `AUDIT` | `1` | `0` coupe l'examen — et le préflight le crie |
| `AUDIT_MODEL` | vide | le modèle de l'examinateur. **À prendre différent de `MODEL`** |
| `AUDIT_MAX_ROUNDS` | `3` | tours d'assèchement par tâche avant de consigner le reste |
| `AUDIT_MAX_TURNS` | `30` | plafond d'appels d'outils de l'examen |
| `AUDIT_DIFF_MAX` | `16000` | octets de diff ou de rapport injectés par extrait ; au-delà, il va lire les fichiers. La consigne passe par stdin. |
| `AUDIT_DISALLOWED(_PATTERNS)` | écriture | ce qui lui est refusé, **en plus** de la denylist du projet |
| `REVIEW_UNAVAILABLE_MAX` | `3` | examens indisponibles **d'affilée** avant l'arrêt en code 22 ; tout verdict lisible remet le compte à zéro. `0` = jamais |

**Un examen qui n'a pas eu lieu.** Une panne de l'examinateur (aucun verdict
lisible) n'arrête pas le tour : c'est un garde-fou de qualité, et une panne
passagère ne doit pas tuer une campagne de nuit. Mais elle ne disparaît plus :
trois campagnes ont fini en code 0 sans un seul examen, avec « code 1 » pour
toute explication (#28). Chaque examen indisponible ajoute une ligne à
`logs/review-missing` (tâche, tour, session, commit), d'une session à l'autre.
Deux arrêts en code 22, au motif distinct :

- `REVIEW_UNAVAILABLE_MAX` examens indisponibles d'affilée : l'examinateur est
  en panne, et chaque tour suivant passerait sans relecture. Le travail du tour
  est déjà commité, la dette d'un assèchement interrompu déjà consignée dans
  `BUGS.md` : réparer l'examinateur (la cause est dans le dernier
  `audit-*.log`), puis relancer ;
- **COMPLETE avec `logs/review-missing` non vide** (`AUDIT=1`) : la suite est
  vérifiée verte, mais des tours n'ont jamais été relus. Le message nomme les
  tâches. Les relire à la main, puis supprimer le fichier : comme un blocage
  déclaré (`BLOCKERS_SECTION`), aucune relance ne sort en 0 avant. Une relance
  sur une campagne déjà COMPLETE ne lance aucun agent : elle revérifie, puis
  refuse ou conclut.

Le code 0 veut donc dire : tout est fait, vérifié, **et** examiné quand
l'examen est actif. `AUDIT=0` coupe les deux gardes avec l'examen.

### La suite d'acceptation cachée — `ACCEPTANCE_CMD`

L'agent voit tous les tests qui le jugent : le sceau du compte de tests arrête
une suppression, pas une assertion affaiblie. `ACCEPTANCE_CMD` (vide = coupée)
est une seconde commande de test que la boucle joue **au seul COMPLETE**, une
fois `TEST_CMD` vérifié vert, avant le code 0 — dans la fin en cours de session
comme dans la relance d'une campagne déjà COMPLETE. Même mécanique que la
suite : `VERIFY_TIMEOUT`, fin attestée, `VERIFY_RETRIES` ; sa sortie va dans
`logs/acceptance-<tour>-<session>.log`. Rouge ⇒ **code 23**, travail commité et
gardé, `status.txt` laissé à COMPLETE, rien n'est rendu à l'agent : sa suite
est verte, celle-ci non, et c'est à un humain de trancher (ajouter des tâches,
repasser `IN_PROGRESS`). Le préflight l'annonce sans jamais citer la commande.

Ce qu'elle est, dit franchement : **cachée des consignes, pas une barrière.**
La commande n'entre ni dans la consigne de l'agent, ni dans celle de
l'examinateur, ni dans l'environnement que la boucle leur transmet. Mais
l'agent n'a pas de bac à sable et lit le disque : `project.sh`, les tests du
dépôt, les journaux `logs/acceptance-*.log` d'une session précédente — et, là
où `/proc` existe, l'environnement initial de la boucle. Pour un vrai secret :
des tests **hors du dépôt**, et `ACCEPTANCE_CMD` posé dans l'environnement du
lancement plutôt que dans `project.sh`.

## Les capacités du projet — réseau, Docker, appels facturés

Par défaut, l'agent n'a pas de réseau au-delà de ce que laisse `DISALLOWED`, pas
de Docker, et aucune commande qui facture (`templates/prompt.md` le dit). Un
projet peut lui en accorder davantage dans `project.sh`. Chaque réglage est
**coupé par défaut** : un projet qui n'en déclare aucun reçoit la consigne
d'avant, octet pour octet. Dès qu'un réglage est actif, la boucle injecte à
chaque tour, juste après `prompt.md`, une section « Capacités de ce projet »
tirée des réglages — `prompt.md` est un fichier de campagne, on ne le retouche
pas pour ça.

| Réglage | Défaut | Ce qu'il fait |
|---|---|---|
| `ALLOWED_HOSTS` | vide (coupé) | Hôtes que les commandes de l'agent peuvent joindre, séparés par des espaces : un nom seul, sans schéma, port ni joker (`api.example.com`, pas `*.example.com` ; un sous-domaine se liste). La boucle démarre un proxy de sortie local qui ne laisse passer qu'eux. La consigne dit : « Les appels réseau sont autorisés uniquement vers ces hôtes. localhost est autorisé. Tout autre hôte est interdit. » WebFetch et WebSearch restent dans `DISALLOWED`. |
| `DOCKER_MODE` | `off` | `harness` : Docker sert à la boucle seule (suite de tests, `project_preverify`) ; les commandes `docker` de l'agent sont refusées au CLI (`Bash(docker:*)`). `agent` : l'agent peut lancer les commandes Docker que liste sa consigne ; `docker push`, `docker login` et `docker system prune` sont refusés au CLI. Les deux modes exigent une machine détectée comme virtuelle. |
| `DOCKER_IMAGES` | vide | Les images permises à `docker run --rm` (mode `agent`), nommées dans la consigne. |
| `DOCKER_ALLOW_NON_VM` | `0` | `1` accepte Docker sur une machine qui n'est pas détectée comme VM. **Décision humaine** : l'accès à Docker est un accès root à la machine, et c'est l'agent qui écrit les Dockerfile et les compose que Docker exécute. |
| `PAID_API_TASKS` | vide (coupé) | Identifiants des tâches (`T10 T11`) qui reçoivent `ANTHROPIC_API_KEY`, sous le nom `HARNESS_ANTHROPIC_API_KEY`. Hors d'elles, ni l'agent, ni l'examinateur, ni la suite de tests ne voient la clé. |
| `PAID_API_SCRIPTS` | vide | Les seules commandes qui peuvent facturer pendant ces tâches ; la consigne les nomme. |
| `PAID_API_MAX_TOKENS` | `0` (aucun) | Plafond cumulé de tokens facturés sur la campagne, mesuré par la fonction `project_paid_api_tokens` de `project.sh` (obligatoire avec un plafond). Atteint ⇒ code 13. |
| `BLOCKERS_SECTION` | vide (coupé) | Titre de `PROGRESS.md` sous lequel l'agent déclare sa tâche bloquée. La boucle s'arrête (code 19). |
| `TEST_CMD_FROM` | `()` | Tableau Bash de `'ID=commande'` : la commande s'ajoute à `TEST_CMD` (par `&&`) à partir du tour de la tâche `ID`. |

### Ce que la boucle tient elle-même

Tout ce qui suit est mécanique, et éprouvé au banc (`selftest.sh capacites`) :

- **La clé retenue.** Avec `PAID_API_TASKS` et `ANTHROPIC_API_KEY` dans
  l'environnement du lancement, la boucle se **relance sans la clé** et en reçoit
  la valeur par un descripteur de fichier — ni argv, ni fichier, ni variable.
  Un simple `unset` ne suffirait pas : sous Linux, l'environnement INITIAL d'un
  processus reste lisible par le même compte (`/proc/<pid>/environ`), et un
  agent qui cherche « sa » clé l'y trouverait chez son parent. Pendant une tâche
  listée, l'agent la reçoit sous le nom `HARNESS_ANTHROPIC_API_KEY`, **jamais**
  sous `ANTHROPIC_API_KEY` : Claude Code la prendrait pour sa propre
  authentification, avant l'abonnement et sans demander en mode `-p`. Sa
  consigne lui dit de la passer sur la seule ligne de commande d'un script
  prévu : `ANTHROPIC_API_KEY="$HARNESS_ANTHROPIC_API_KEY" python scripts/…`.
- **L'exception, dite au démarrage.** Si Claude Code n'a **aucune autre
  connexion** (`claude auth status` échoue sans la clé et réussit avec), la lui
  retirer casserait la campagne : la boucle la lui laisse à chaque tour et
  l'écrit en ⚠. Ses commandes peuvent alors la lire, et seule la consigne
  interdit un appel facturé hors des tâches listées. Le remède : connecter
  Claude Code (`claude auth login`, ou `CLAUDE_CODE_OAUTH_TOKEN`).
- **Sans clé**, les tâches facturées tournent quand même : leur consigne dit
  « la clé est ABSENTE » et renvoie à ce que prévoit le plan. Un plan qui saute
  des étapes quand la clé manque est suivi, la boucle ne s'en mêle pas.
- **La clé dans les journaux** : effacée de `logs/` (remplacée par
  `[REDACTED]`) avant que la trace du tour ne s'affiche, et une dernière fois en
  sortie. **La clé dans le dépôt** (un commit du tour, ou un fichier de
  l'arbre) : arrêt en **code 21** avant tout commit ou sauvetage par-dessus.
  L'historique, seul l'humain le réécrit — puis il révoque la clé. Limite : seule
  la valeur exacte est cherchée ; une clé encodée (base64…) passe.
- **Le plafond de tokens.** `project_paid_api_tokens` rend sur stdout un
  entier, les tokens déjà facturés, lus dans les rapports des scripts ; une
  sortie illisible arrête aussi (code 13 : un plafond qu'on ne sait pas mesurer
  serait inerte). Il se vérifie au démarrage et après chaque tâche facturée :
  **un tour peut le dépasser** avant d'être arrêté. Les budgets par exécution
  ou par étape relèvent des scripts et de la consigne de la tâche, pas de la
  boucle.

  ```bash
  project_paid_api_tokens() {   # exemple : un total par rapport, une ligne chacun
    cat reports/*.tokens 2>/dev/null | awk '{ n += $1 } END { print n + 0 }'
  }
  ```
- **Docker exige une VM.** `systemd-detect-virt`, quand il existe, tranche ;
  sinon le fabricant et le produit DMI, puis le drapeau `hypervisor` de
  `/proc/cpuinfo` (Linux), `Win32_ComputerSystem` (Windows),
  `kern.hv_vmm_present` (macOS). WSL est refusé : il monte les disques de
  l'hôte. Hors VM, le préflight refuse, sauf `DOCKER_ALLOW_NON_VM=1`. Le ménage
  entre deux vérifications reste un crochet du projet :

  ```bash
  project_preverify() { docker compose down --remove-orphans >/dev/null 2>&1; true; }
  ```
- **Le blocage déclaré.** Après chaque tour, une entrée sous le titre
  `BLOCKERS_SECTION` de `PROGRESS.md` qui nomme la tâche du tour
  (`- **[T7]** cause — ce qui manque`) arrête la campagne en **code 19**. Au
  démarrage, une première tâche non cochée encore bloquée arrête aussi, sans
  lancer d'agent : on lève le blocage, on retire l'entrée, on relance.
- **La suite qui grandit avec le plan.** `TEST_CMD_FROM=('T8=./scripts/e2e.sh')`
  ajoute la commande dès que T8 est la tâche du tour ou qu'elle est cochée — la
  vérification du tour T8 la joue déjà. `--check` affiche la commande du moment,
  et la consigne de chaque tour aussi.
- **Le proxy de sortie** (`egress-proxy.py`, bibliothèque standard Python) :
  démarré une fois par session sur 127.0.0.1, arrêté avec la boucle — ou de
  lui-même si le verrou disparaît. Il écrit `logs/egress.env` (`HTTPS_PROXY`,
  `HTTP_PROXY`, `NO_PROXY=localhost,127.0.0.1,::1`, `NODE_USE_ENV_PROXY=1`),
  que les commandes de l'agent chargent par `BASH_ENV` et `CLAUDE_ENV_FILE`. Le
  CLI lui-même n'est pas proxifié : son trafic vers son fournisseur ne passe pas
  par la liste. Un hôte hors liste reçoit un 403 qui dit pourquoi ; chaque
  tentative est consignée (`logs/egress.log`, ALLOW / DENY), et un tour qui a
  essuyé un refus le dit dans `loop.log`.

### Un garde-fou, pas une barrière : le réseau

Le proxy n'arrête que ce qui l'honore : curl, pip, `requests` et `urllib` en
Python, la plupart des SDK, le `fetch` de Node sur les versions qui lisent
`NODE_USE_ENV_PROXY`. Il ne voit pas une socket brute, une version de Node plus
ancienne, un navigateur lancé par un test, le démon Docker ni les conteneurs —
et l'agent peut le désactiver d'un `unset`. Il évite l'appel accidentel et
laisse une trace ; il n'arrête pas un agent qui veut sortir.

La barrière, c'est un **pare-feu de sortie sur la VM**, posé par un humain avec
`sudo` **avant** la campagne. Le moteur n'en livre pas : il n'en appliquerait
aucun de lui-même, et une règle n'arrête l'agent que s'il ne peut pas la
défaire. Trois conditions, à vérifier sur la machine :

1. le compte de l'agent n'a **pas** `sudo` pendant la campagne ;
2. il n'est **pas** dans le groupe `docker` — ce groupe vaut root, et le trafic
   des conteneurs passe par la chaîne `FORWARD` (`DOCKER-USER`), pas `OUTPUT` ;
3. les hôtes de Claude Code lui-même restent joignables : il tourne sous le
   même compte que les commandes de l'agent, si bien que tout hôte ouvert au
   CLI l'est aussi à l'agent.

Esquisse nftables, filtrée par compte, **non éprouvée par le banc** (les
adresses d'un hôte derrière un CDN changent : à résoudre au moment de la pose,
et à reposer) :

```bash
# en root ; <uid> = id -u du compte de l'agent
nft add table inet harness_egress
nft add chain inet harness_egress out '{ type filter hook output priority 0 ; policy accept ; }'
nft add rule inet harness_egress out meta skuid <uid> oif lo accept
nft add rule inet harness_egress out meta skuid <uid> udp dport 53 accept
nft add rule inet harness_egress out meta skuid <uid> ip daddr '{ <adresses des hôtes permis> }' tcp dport 443 accept
nft add rule inet harness_egress out meta skuid <uid> counter reject
# retrait après la campagne : nft delete table inet harness_egress
```

### Ce qui n'est QUE dit à l'agent

- Docker en mode `agent` : la liste des commandes permises (`docker compose
  build|up|down|ps|logs|exec|run|version|config`, `docker build`, `docker run --rm` sur les
  images de `DOCKER_IMAGES`), et les interdits autres que `push`, `login` et
  `system prune` : `--privileged`, un montage hors du dépôt, la suppression de
  conteneurs, d'images ou de volumes d'autres projets.
- Appels facturés : seulement par `PAID_API_SCRIPTS`, dans les budgets de
  tokens que fixe la tâche ; aucun hors des tâches listées quand Claude Code
  garde la clé (l'exception ci-dessus).
- Réseau : ne pas contourner le proxy.

### Avec Codex

`TEST_CMD_FROM`, `BLOCKERS_SECTION`, le plafond de tokens, l'exigence d'une VM
et la rétention de la clé ne dépendent pas du CLI. Le réseau, Docker côté agent
et les appels facturés sont câblés pour Claude Code, et le préflight le dit :
avec `codex exec --sandbox workspace-write` (le bac à sable de l'agent), les
commandes n'ont **aucun** réseau, proxy local compris. Le seul interrupteur,
`-c sandbox_workspace_write.network_access=true` dans `CODEX_EXTRA_ARGS`,
ouvre tous les hôtes d'un coup, et que son shell honore alors le proxy dépend
de l'environnement que Codex lui transmet (`shell_environment_policy`) — non
vérifié. Docker sous ce bac à sable n'est pas documenté. Codex en **examinateur** n'est pas concerné : en lecture seule, il ne
reçoit jamais la clé. `parallel.sh` refuse tous ces réglages : la clé resterait
dans l'environnement du coordinateur, la suite intégrée ignorerait
`TEST_CMD_FROM`, et N piles Docker se disputeraient les mêmes ports.

## Le chantier parallèle — plusieurs tâches de front (`parallel.sh`)

`./harness/parallel.sh N` mène jusqu'à N tâches en même temps SANS toucher aux
garanties de la boucle (issue #27). Le principe : **le parallélisme vit dans la
topologie git, pas dans le moteur.**

```
TODO.md (campagne, branche d'intégration)
   │  tâches [P] contiguës = un lot
   ▼
ouvrier 1 : worktree ../projet-par-t3, branche par/t3, loop.sh NORMAL ─┐
ouvrier 2 : worktree ../projet-par-t4, branche par/t4, loop.sh NORMAL ─┤─▶ intégration
                                                                       │   SÉQUENTIELLE
                merge --no-ff, suite COMPLÈTE rejouée, commit ◀────────┘
                conflit ou rouge → la tâche est REFAITE sur la base à jour
```

- **`[P]` dans `TODO.md`** dit ce qui est parallélisable, et se pose au
  planning (`/prepare-plan-to-harness-loop`) : c'est celui qui découpe qui sait
  ce qui est indépendant. Un groupe CONTIGU de cases `[P]` part de front ; une
  case sans `[P]` est une barrière (lot de 1). L'ordre reste contractuel.
- **Chaque ouvrier est un `loop.sh` ordinaire** dans son worktree, sur une
  campagne réduite à UNE tâche : examen, sauvetage, quota, arrêt propre — tout
  ce que la boucle sait faire vaut pour lui. Sa seule fin heureuse est un
  COMPLETE vérifié (un `rc=0` seul ne suffit pas : une pause en produit un).
- **L'intégration est la seule file critique, et elle reste séquentielle** :
  merge d'une branche à la fois, fichiers de campagne tenus par le chef (c'est
  lui qui coche la case et récolte les entrées de `PROGRESS.md`), suite
  complète rejouée AVANT chaque commit, plancher du compte de tests respecté
  (`[tests:-N]` compris). La garantie « un seul acteur entre deux mesures »
  est intacte.
- **Jamais de résolution de conflit automatique** : conflit hors campagne ou
  suite rouge → merge abandonné, la tâche retourne en file et est REFAITE sur
  la base à jour, le diff du premier essai en indice
  (`harness/logs/replay.diff`). Un rejeu (`PAR_REPLAY_MAX=1`) ; ensuite code
  20, chantier conservé pour inspection.
- **Arrêt et reprise** : `--stop` (ou Ctrl-C) laisse chaque ouvrier finir son
  tour, n'intègre rien de plus, sort en 130 ; l'état (un fichier par tâche
  dans `logs/parallel/tasks/`) fait tout reprendre au prochain lancement — un
  ouvrier arrêté REPART DANS SON WORKTREE, sans toucher au budget de rejeu.
  `--status` montre le chantier, `--clean` le nettoie quand plus rien ne vit.
- **Plafonds de campagne** : `MAX_COST`, `MAX_TOKENS` et `MAX_WALL_MINUTES`
  valent pour TOUTE la campagne, ouvriers réunis. Le chef ne lance plus aucun
  ouvrier une fois l'un d'eux atteint (codes 10, 13, 14, le travail intégré
  est gardé), et chaque nouvel ouvrier part avec ce qui reste. Limite : des
  ouvriers déjà en vol peuvent ensemble dépasser ce reste, d'au plus N−1 fois
  lui. `MAX_TURNS` ne s'applique pas : chaque ouvrier a `WORKER_MAX_TURNS`.
- **Journaux** : ceux de chaque ouvrier sont gardés dans
  `logs/parallel/logs/<tâche>-r<rejeu>/` avant que son worktree disparaisse, et
  ses lignes rejoignent `turns.tsv`, `audit.tsv` et `events.jsonl` du chef : le monitor voit
  les tours, le coût, les jetons et les examens de la campagne. La fin du chef
  affiche le total (`ℹ campaign total: …`).
- **Examens manquants** (code 22) : un ouvrier dont l'examinateur tombe
  (`REVIEW_UNAVAILABLE_MAX`) arrête le chef, son worktree repart tel quel à la
  relance ; un ouvrier COMPLETE dont un tour n'a pas été examiné s'intègre, ses
  lignes de `logs/review-missing` rejoignent celles du chef, et la fin du chef
  refuse le code 0 comme `loop.sh`. `ACCEPTANCE_CMD` est **refusé** : chaque
  ouvrier la jouerait sur sa campagne d'une tâche. La retirer pour le chantier,
  puis lancer `loop.sh` une fois la campagne COMPLETE : il revérifie et la joue.

Ce que ça coûte, dit franchement : le quota est multiplié par N ; la
vérification d'intégration reste séquentielle (si la suite dure 10 minutes, le
gain plafonne — Amdahl) ; et la suite du projet doit supporter N exécutions
SIMULTANÉES (une par worktree) — un port fixe, une base partagée ou un
`STOP_APP` qui tue au nom du processus l'interdisent. Réglages :
`PARALLEL_MAX` (plafond machine), `WORKER_MAX_TURNS`, `PAR_REPLAY_MAX`,
`PAR_POLL` — dans `project.sh` ou l'environnement.

## Le banc — valider le moteur sans dépenser un centime

```bash
./harness/selftest.sh          # tous les cas
./harness/selftest.sh rescue   # les cas dont le nom contient « rescue »
KEEP=1 ./harness/selftest.sh   # garder les dépôts jetables pour inspection
```

`fake-agent.sh` imite le flux `stream-json` du vrai CLI et joue une action
scriptée (commiter, laisser un chantier sale, casser la suite, supprimer un
test, revendiquer `COMPLETE`, tomber en `error_max_turns`, renvoyer un 529…).
`selftest.sh` monte un dépôt git synthétique par cas et vérifie le code de
sortie **et** les effets de bord. Le faux agent tient aussi le rôle de
l'**examinateur** — verdicts scriptés par `FAKE_AUDIT_SCENARIOS`, compteur et
argv séparés, faute de quoi un examen consommerait le scénario du tour suivant
et décalerait tous les cas. L'examen est **coupé par défaut sur le banc**
(`AUDIT=0` dans le `project.sh` synthétique) : les cas qui l'éprouvent le
rallument.

Le dernier cas du banc lance `monitor-selftest.cjs` (si `node` est là), qui éprouve
la **logique du tableau de bord** sans navigateur : lecture de `TODO.md`, de
`turns.tsv`, de `loop.log`, de `BUGS.md`, reconnaissance des sorties de runners
(.NET, jest/vitest, pytest, go, cargo, maven), et cohérence des identifiants DOM.

Le header du monitor identifie aussi l'IA qui travaille et son rôle courant
(`execution` ou `review`). Il suit aussi bien `turn-*.jsonl` que
`audit-*.jsonl`, préfère un champ `provider` explicite dans le flux et, pour les
anciens flux, déduit prudemment Claude ou ChatGPT/Codex du nom du modèle. Les
badges des fournisseurs (des monogrammes neutres, pas les logos des marques) vivent dans `assets/` et font partie du kit exporté.

Le monitor ne confond plus verrou et preuve de vie. La boucle écrit
`logs/runtime.state` (état, rôle, fournisseur, motif et code de sortie) et un
`logs/heartbeat` rafraîchi par un petit processus indépendant. Un verrou resté
après un arrêt brutal mais dont le heartbeat est périmé est affiché
**INTERRUPTED**, jamais « running ». Les moteurs anciens, qui ne produisent pas
encore ces fichiers, conservent le repli historique sur `.lock/`.

### En intégration continue

Le harness a vocation à vivre dans son propre dépôt. La seule garantie que le
moteur marche encore, c'est qu'un humain pense à lancer le banc — autant ne pas
en dépendre. Le kit livre `ci/github-actions.yml` : sur `push` et
`pull_request`, `ubuntu-latest`, node et python installés, il joue `./lint.sh`
puis `./selftest.sh`.

**Il doit être déplacé en `.github/workflows/` à la racine du dépôt DU
HARNESS** — une Action ne se déclenche pas depuis un sous-dossier, laissé dans
`ci/` le fichier est un gabarit inerte :

```bash
mkdir -p .github/workflows && git mv ci/github-actions.yml .github/workflows/harness.yml
```

Il n'a **rien à faire** dans le `.github/` d'un projet hôte : il éprouve le
moteur, pas le projet. Si le moteur y vit dans un sous-dossier plutôt qu'à la
racine, ajouter un `working-directory` (le fichier dit où).

**À rejouer après toute modification de `loop.sh`.** C'est gratuit, et c'est la
seule manière de vérifier un garde-fou sans attendre qu'il se déclenche en
pleine campagne. Ce banc a trouvé, le jour où il a été écrit, trois défauts que
la relecture avait laissés passer : une sortie de test écrite *dans* le dépôt
(qui déclenchait un sauvetage à tort et rendait le garde-fou « aucun commit »
inerte) ; des guillemets imbriqués qui mutilaient silencieusement le
`project.sh` généré pour node, go, maven et gradle — le compteur de tests
devenait faux sans la moindre erreur ; et, côté tableau de bord, un motif de
verdict `.NET` qui attendait `Passed:` avant `Failed:` alors que `dotnet test`
imprime l'inverse — le KPI « build / tests » n'avait donc jamais rien montré de
juste sur une suite verte.

## Le tableau de bord

`python3 monitor-server.py` **depuis le dossier du harness**, puis ouvrir l'URL
imprimée. Le port libre est réservé par le système. Le monitor ne fait que lire.

Ce qu'il met en tête, avant même le coût : les **garde-fous inactifs**. Un
harness dont `DISALLOWED` est vide, dont `COLLECT_CMD` est vide ou dont le
comptage rend 0 tourne sans filet — le moteur l'annonce une fois au démarrage,
dans un flot que personne ne lit. Une campagne peut se dérouler « parfaitement »
avec l'anti-triche inerte.

Vient ensuite le **verdict de la suite rejouée par la boucle** après chaque tour
(`loop.log`), à ne pas confondre avec ce que l'agent raconte : le tableau de
bord suffixe d'un `?` un verdict lu dans le flux de l'agent et non vérifié. Puis
la dette : commits sans test neuf, commits de **sauvetage** (faits par la boucle,
tests verts mais tâche jamais relue), défauts trouvés hors tâche.

Trois rubans, trois axes. **Durée par tour** et **coût par tour** racontent la
session ; la **frise des tickets** raconte la campagne : une case par tâche,
dans l'ordre de `TODO.md`, verte si faite, ambre sur celle du tour, **grise
tant qu'elle attend**. Les rubans du haut portent bien un prévisionnel gris,
mais ses barres sont des *tours* estimés et anonymes — elles disent « il reste
sans doute douze tours », jamais *ce qu'il reste à faire*. La frise répond à
l'autre question, sans dérouler l'onglet des lots : les lots y sont séparés
d'un écart, l'infobulle donne l'identifiant et le libellé, et la vue se
recentre toute seule sur la case ambre. Elle lit **aussi `TODO-archive.md`** :
sans cela, `--archive-done` faisait reculer l'avancement affiché, effondrait
le rythme observé et doublait le prévisionnel — les tâches sorties de
`TODO.md` restent des tâches faites.

Les cinq vues — batches, human review, live, turn tools, supervision — sont des
**onglets** : une seule à l'écran, sur toute la hauteur. En grille, chacune
défilait dans sa boîte et le flux était plafonné à 46 vh, qu'il fallait aller
chercher en bas de page. L'onglet choisi survit au poll et au rechargement.

Le KPI **« agent context »** donne l'occupation de SA fenêtre pendant son
tour, lue sur le dernier message de son flux (les trois compteurs d'entrée
décrivent le même prompt ; le `usage` du `result`, lui, est un cumul sur tout le
tour et ne vaut rien comme jauge). Il vire à l'ambre à 70 %, au rouge à 90 % :
un tour qui approche du plafond va se faire compacter, et le signal utile —
« la tâche était trop grosse » — n'apparaît nulle part ailleurs.

Le pourcentage n'est affiché que si le modèle annoncé par le reçu `init` porte
le suffixe `[1m]` (⇒ 1 M) ; **sinon on affiche le nombre de jetons, sans ratio**.
Rien d'autre dans le flux ne dit la fenêtre d'un modèle, et la supposer mène à
des chiffres faux : mesuré sur 40 tours réels, un modèle sans suffixe a atteint
**235 069 jetons**, soit 117 % d'une borne à 200 k qu'on avait crue sûre.

Le KPI « turn » affiche **`T3 / 8`** — le tour courant sur le plafond demandé à
la session (lu dans l'en-tête de tour de `loop.log`) : sans le second nombre, on
ne sait pas s'il reste un tour ou trente. Et quand le verrou disparaît, un
**voile central** annonce la fin — `DONE` si la campagne est terminée, sinon
`SESSION ENDED` avec le motif d'arrêt réel. C'est le seul élément modal, parce
que c'est le seul moment où il n'y a plus rien à surveiller : autrement, une
boucle qui a rendu la main ressemble trait pour trait à un agent qui réfléchit.

Les KPI de coût et les frises affichent par défaut la **session courante**.
Le sélecteur permet de consulter tout l'historique conservé dans
`logs/turns.tsv`, sans déplacer ce fichier entre deux sessions.

## Le bilan des campagnes — `report.py`

```bash
python3 harness/report.py harness                                  # une campagne
python3 harness/report.py ../essai-a/harness ../essai-b/harness    # côte à côte
python3 harness/report.py harness --json                           # pour une machine
```

Le tableau de bord raconte la session en cours ; `report.py` fait le compte
d'une campagne entière, après coup. Il prend le dossier du harness ou son
`logs/`, en accepte plusieurs (une colonne par campagne) et ne lit que
`logs/turns.tsv` et `logs/audit.tsv` — plus `TODO.md` et `TODO-archive.md` pour
les cases cochées. Une valeur que ces fichiers ne portent pas s'affiche `n/a`
(`null` en JSON), jamais `0` : une campagne ancienne, sans note `VERIFY` ni
`REVIEW`, reste lisible.

| Ligne | Ce qu'elle compte |
|---|---|
| `sessions` | valeurs distinctes de `campaign_session=` sur les lignes de tentative |
| `tasks worked` · `reviewed` · `ticked` | tâches (`task=`) qui ont eu une tentative ; tâches qui ont reçu un verdict (`audit.tsv`) ; cases cochées |
| `attempts`, `turns`, `… per task` | une ligne `essaiN` est une tentative ; un tour est un couple (session, `T<n>`) par tâche, car `turn` repart à zéro à chaque session. Les moyennes « par tâche » divisent le total de la campagne par `tasks worked` |
| `cost` / `tokens`, `execution` / `review` | exécution : les lignes de tentative ; examen : les notes `REVIEW`, une par appel d'examinateur (deux en double examen). `(+N unpriced)` : des appels sans prix publié manquent au total, qui n'est qu'un minimum |
| `unpriced calls` | appels dont `cost_usd` n'est pas un nombre : Codex, tour coupé, CLI mort sans ligne de bilan |
| `first-pass CLEAN rate` | parmi les premiers examens d'une tâche (`examen=1/…`), la part rendue `CLEAN` |
| `review rounds per reviewed task` | examens rendus (`clean` ou `retouches`) par tâche examinée |
| `fixes per reviewed task` | retouches demandées, toutes rondes cumulées, par tâche examinée |
| `unavailable reviews` | verdicts `indisponible` : des tours que personne n'a examinés |
| `tasks that hit AUDIT_MAX_ROUNDS` | verdicts `retouches` au dernier rang permis (`examen=3/3`) : le reste est parti dans `BUGS.md` |
| `flakes`, `verify time` | notes `FLAKE` ; durée cumulée des notes `VERIFY` et nombre de runs |
| `quota waits` | notes `QUOTA` et attente cumulée annoncée |
| `declared test drops`, `commits without test` | notes `TESTS-DROP` et `SANS-TEST` |
| `stops on request` | lignes `ARRET` (`--stop`) |
| `execution, provider …` · `review, model …` | la ventilation. `turns.tsv` n'écrit **pas** le modèle d'exécution, seulement le fournisseur (`provider=`) ; une note `REVIEW` porte le modèle de l'examinateur (`model=`, `default` pour celui du CLI) |

Les notes de `turns.tsv` ne portent ni session ni tâche : elles héritent de
celles de la ligne de tentative la plus proche au-dessus. En chantier parallèle,
les lignes de chaque ouvrier rejoignent d'un bloc les fichiers du chef : le
rapport sur le dossier du chef couvre toute la campagne. Le JSON donne en plus,
tâche par tâche, les tours et le coût d'exécution et d'examen.

**Comparer deux campagnes** — même `TODO.md`, un autre `MODEL` ou une autre
consigne : les faire tourner dans deux copies du projet, puis passer les deux
dossiers à `report.py`. Les lignes qui tranchent d'ordinaire : le taux `CLEAN`
au premier examen et les retouches par tâche (la qualité vue par
l'examinateur), les tours par tâche, le coût par tâche lu avec ses appels sans
prix. Un écart sur trois tâches ne prouve rien.

## Les fichiers

| Fichier | Rôle | Qui écrit |
|---|---|---|
| `loop.sh` | le moteur | personne |
| `project.sh` | tout ce que le moteur sait du projet hôte | l'humain, une fois |
| `digest.py` | rend lisible le flux `stream-json` d'un tour | personne |
| `report.py`, `report-test.py` | le bilan chiffré d'une ou plusieurs campagnes, lu dans `turns.tsv` et `audit.tsv`, et son test | personne |
| `egress-proxy.py` | le proxy de sortie d'`ALLOWED_HOSTS` ; écrit `logs/egress.env`, `logs/egress.log` (ALLOW / DENY) | personne |
| `init.sh` | installe le harness dans un dépôt neuf, et **exporte** le moteur (`--export`) | personne |
| `lint.sh` | fait respecter les **deux règles absolues** | personne |
| `VERSION` | la version du moteur (semver, bumpée à la main ; `--export` y joint le sha du commit source) | l'humain, à chaque évolution |
| `PORTAGE.md` | le mode d'emploi d'intégration, écrit comme un prompt pour un agent | personne |
| `ci/github-actions.yml` | le banc en CI — **à déplacer en `.github/workflows/`** dans le dépôt du harness | personne |
| `templates/` | gabarits de campagne + commandes Claude Code | personne |
| `assets/` | badges neutres des fournisseurs, utilisés par le monitor, sans dépendance réseau | personne |
| `fake-agent.sh`, `selftest.sh` | le banc | personne |
| `harness-monitor.html` | tableau de bord (servir le dossier en HTTP) | personne |
| `monitor-selftest.cjs` | éprouve la logique du tableau de bord (`node`) | personne |
| `monitor-server.py`, `monitor-server-test.py` | serveur HTTP local à port libre et son test | personne |
| `regression-tests.sh` | cas d'exploitation exécutés par `selftest.sh` | personne |
| `logs/review-integrity.block`, `logs/stop-unconfirmed` | marqueurs BLOQUANTS (codes 17 et 18) : à lever à la main après inspection, ou par `--confirm-stopped` | la boucle |
| `logs/review-missing` | une ligne par examen indisponible (tâche, tour, session, commit) ; non vide, COMPLETE sort en code 22 — à supprimer après relecture humaine | la boucle |
| `SPEC.md` | l'objectif GELÉ | personne (empreinte vérifiée) |
| `TODO.md` | les tâches, ordonnées | l'agent (coche, ajoute — ne supprime jamais) |
| `PROGRESS.md`, `DECISIONS.md`, `BUGS.md` | journal, décisions, défauts + restes humains | l'agent |
| `LESSONS.md` | l'historique des leçons qui ont façonné le moteur — lecture humaine, hors du parcours de l'agent (propre à l'installation d'origine, facultatif au portage) | personne |
| `status.txt` | `IN_PROGRESS` / `COMPLETE` (revendication vérifiée) | l'agent |
| `.lock/` | le verrou (`mkdir` atomique) ; `.lock/info` = PID du chef, branche, heure, session — ce que lit `--stop` | la boucle |
| `logs/gel.sha` | le sceau de l'objectif gelé (empreinte, campagne, fichiers), vérifié à chaque session | la boucle |
| `logs/MAX_COST`, `logs/MAX_TOKENS`, `logs/MAX_WALL_MINUTES`, `logs/MAX_TURNS` | consignes à chaud : une valeur, lue en tête du tour suivant puis consommée | l'humain, pendant une session |
| `logs/runtime.state`, `logs/heartbeat` | état terminal lisible et preuve de vie ; permettent au monitor de reconnaître un arrêt brutal malgré un verrou orphelin | la boucle |
| `prompt.md` | la consigne envoyée à chaque tour | personne |
| `logs/` | traces (hors git) : `turn-N.jsonl` brut qui grossit en direct, `turn-N.log` digest lisible, `turn-N.debug.log` couche API, `turns.tsv` une ligne par tentative, `loop.log` ce que la **boucle** décide, `audit-N.*` l'examen d'un tour (consigne, flux, rapport), `audit.tsv` l'examen tâche par tâche | la boucle |
| `logs/events.jsonl` | le journal STRUCTURÉ : une ligne JSON par événement (tentative, vérification, examen, début et fin de session…), à côté de chaque ligne de `turns.tsv` et `audit.tsv` — schéma ci-dessous | la boucle |

### Le journal structuré — `logs/events.jsonl`

`turns.tsv` reste le format du monitor (et de `parallel.sh`) : neuf formes de
ligne, des paires `clé=valeur` dans du texte libre. `events.jsonl` dit la même
chose pour tout autre outil : un objet JSON par ligne, qui s'accumule d'une
session à l'autre, écrit en bash sans python. Une écriture ratée ne fait jamais
échouer la boucle.

**Champs communs**, sur chaque ligne : `v` (version du schéma, `1`), `ts`
(ISO 8601 avec décalage UTC, `2026-12-07T10:42:09+0100`), `session` (la session
de campagne, celle des noms de fichiers ; vide hors session, par exemple
pendant `--rescue`), `turn` (repart à 0 à chaque session : la clé d'un tour est
`session` + `turn`), `kind`, et `task` quand la tâche est connue. Une valeur
vide est omise ; une valeur n'est un nombre JSON que si elle en a la forme
stricte (`08` et `?` restent des chaînes : `cost_usd: "?"` = appel sans prix
publié).

| `kind` | Quand | Champs |
|---|---|---|
| `session_start` | préflight passé | `engine`, `project`, `branch`, `provider`, `model`, `audit`, `collab_mode`, `reviewer`, `review_model`, `max_turns`, `max_cost`, `max_tokens`, `max_wall_minutes` |
| `attempt` | chaque passage de l'agent | `model` (celui passé au CLI : tag `[model:…]` de la tâche, sinon `MODEL`, sinon `default`), `attempt`, `rc`, `duration_s`, et les paires de `HARNESS_RESULT` : `subtype`, `is_error`, `num_turns`, `duration_ms`, `cost_usd`, `cli_session` (la session du CLI), `provider`, `input_tokens`, `cached_tokens`, `output_tokens`, `total_tokens` |
| `verify` | chaque vérification de la suite | `duration_s`, `verdict` (`green`, `red`, `flake`), `runs`, `context` |
| `flake` | rouge puis vert au rejeu | `red_run`, `green_run`, `context` |
| `review_call` | chaque appel d'un examinateur | `reviewer`, `model` (`default` = celui du CLI), `rc`, et les paires de `HARNESS_RESULT` comme `attempt` |
| `review` | chaque examen conclu (un ou deux appels) | `round`, `max_rounds`, `fixes`, `verdict` (`clean`, `fixes`, `unavailable`), `reviewers`, `cost_usd`, `duration_s` ; ses jetons sont ceux de ses `review_call` |
| `quota` | attente de quota | `wait_s`, `waits`, `max_waits` |
| `tests_drop` | baisse de tests déclarée (`[tests:-N]`) | `tests_before`, `tests_after` |
| `no_test` | tour commité sans nouveau test | `tests`, `commit` |
| `stop` | `--stop` avant vérification | `rc` (130), `reason`, `sha` |
| `session_end` | toute sortie de session, préflight raté compris | `exit_code`, `phase`, `reason`, `cost_usd`, `tokens`, `unpriced_calls`, `unmeasured_calls`, `reviews`, `reviews_unavailable` |

**Versions.** Ajouter un champ ou un `kind` ne change pas `v` : un lecteur
ignore ce qu'il ne connaît pas. Renommer ou retirer un champ, ou changer son
sens, fait passer `v` à la valeur suivante. Le chantier parallèle verse les
lignes de chaque ouvrier dans `events.jsonl` du chef, comme `turns.tsv` ; deux
ouvriers lancés la même minute y partagent `session`, et `task` les départage.

## Le cycle de vie, en commandes Claude Code

`init.sh` les installe dans `.claude/commands/` :

| Commande | Rôle |
|---|---|
| `/prepare-plan-to-harness-loop <doc>` | convertit un plan en lot de tâches compatibles (décisions tranchées d'abord, étapes humaines dans `BUGS.md`) |
| `/start-harness-loop` | état des lieux, avertissements, préflight, lancement en arrière-plan, bilan |
| `/harness-parallel N` | chantier parallèle : N tâches `[P]` de front en worktrees, intégration séquentielle vérifiée |
| `/harness-status` | tableau de bord en lecture seule + diagnostic d'arrêt |
| `/stop-harness-loop` | arrêt propre (processus + verrou) |
| `/finish-harness-campaign` | clôture : vérification du fini, relecture des commits, reste-à-faire humain |
| `/new-harness-campaign` | réamorce le harness pour un nouvel objectif |
| `/harness-update` | met à jour le moteur depuis sa source, après avoir arrêté et sauvé la campagne en cours |
| `/harness-reset` | remet le harness à neuf : campagne effacée et archivée dans git, moteur intact |

## Trois pièges de portage déjà payés

- **Un répertoire de travail par boucle.** Deux sessions dans le même dossier
  partagent un seul `HEAD` : l'une bascule de branche pendant que l'autre écrit,
  et les `git add -A` des tours emportent le travail du voisin. Ce n'est pas
  réparable dans `loop.sh` — le code 12 le *détecte*, il ne l'empêche pas. La
  règle : **un `git worktree add ../<campagne> -b campagne-<nom>` par
  campagne**, chacun sa branche. Vécu : le désordre a été imputé au moteur, puis
  à une seconde boucle — trois diagnostics faux avant la vraie cause.
- **Les traces ne doivent pas entrer dans le dépôt hôte.** Le moteur écrit
  lui-même `logs/.gitignore` (contenant `*`) et ne dépend donc plus du
  `.gitignore` du projet. Sans ça, mesuré sur un projet vierge : l'arbre paraît
  sale à chaque tour, un sauvetage se déclenche à tort, et le garde-fou « aucun
  commit » devient **inerte**. Si des logs ont déjà été commités une fois :
  `git rm -r --cached harness/logs`.
- **Une alternance `|` passée par variable dans un motif de `case` ne s'évalue
  pas.** D'où `TEST_PATHS_RE` en expression régulière et non en glob : la
  version glob rendait le comptage muet au lieu de le déclencher.

## Historique des versions

Depuis 2.8.0, l'historique est tenu en anglais dans [`CHANGELOG.md`](CHANGELOG.md),
livré avec le kit. Cette section garde les versions 1.0.0 à 2.7.1.

### 2.7.1 — arrêts fiables sous charge

- **#36** : un signal reçu entre la prise du verrou et la pose des traps laissait
  un `.lock` orphelin, parfois sans `pid`. Un trap minimal le rend désormais dès
  la création du verrou.
- **#35** : au banc, l'arrêt d'une boucle s'attend par sondage, avec une borne
  large (120 s) au lieu de 25 s fixes. Le signal part une fois les traps posés.
  Sous charge, deux cas d'arrêt ne rougissent plus à tort.
- **#34** : `parallel.sh` valide `VERIFY_RETRIES` et annonce le coût du rejeu,
  comme `loop.sh`.

### 2.7.0 — vérification lisible, garde-fous fiables

Retour de la campagne Arène F2-1 et revue croisée Claude/Codex/Jev du
14 octobre 2026 :

- **#33** : la durée de la vérification et celle de l'examen apparaissent dans
  `loop.log`. `turns.tsv` reçoit une note `VERIFY` (durée, verdict, nombre de runs)
  et l'`AUDIT` gagne une `duree=`. On voit enfin où passe le temps d'un tour.
- **#30** : le rejeu intégral annonce son coût (durée du run rouge, rejeux
  restants) et rappelle `VERIFY_RETRIES=0`. `VERIFY_RETRIES` doit être un entier
  de 0 à 999 ; toute autre valeur est signalée et ne donne aucun rejeu.
- **#32** : un tour de correction n'impose plus à l'agent de jouer la suite
  complète, ce qui contredisait les projets dont le sandbox ne le permet pas. La
  boucle la rejoue après le tour, comme pour un tour ordinaire.
- **#31, #29** : sous `pipefail`, un `producteur | grep -q` peut perdre un SIGPIPE
  et lire « absent » un motif présent. Ce motif est retiré du moteur et du banc,
  car il pouvait aveugler la détection d'un fichier de test supprimé.
- **#26** : dans une copie installée, la règle 1 du lint ne cherche le nom du
  projet que dans les fichiers qui ont divergé du manifeste. Un projet nommé
  `proj` n'est plus rouge dès l'installation.

### 2.6.0 — le chantier parallèle

`parallel.sh` (issue #27, revue croisée Claude/Codex du 24 septembre 2026) :
plusieurs tâches `[P]` menées de front dans des worktrees, intégration
séquentielle vérifiée, replay au lieu de résolution de conflit, état
reprenable. `loop.sh` inchangé — le parallélisme vit dans la topologie git.
Marqueur `[P]` documenté dans les gabarits, commande `/harness-parallel`,
réglages `PARALLEL_MAX` et `WORKER_MAX_TURNS` dans `project.sh`.

### Migration vers 2.0.0

Rupture assumée par rapport à 1.16.x, décidée après double relecture (Claude,
Codex, 9 septembre 2026) :

- **Trois commandes d'arrêt, au sens fixé.** `--pause` finit le tour, vérifie et
  sauvegarde (code 0). `--stop` retrouve son sens historique : l'agent en cours
  finit, rien n'est vérifié ni sauvé, code 130, `--rescue` récupère — et passe
  par un fichier `.lock/stop` lu aux points de contrôle, jamais par un signal.
  `--stop-now` interrompt l'agent immédiatement (code 130). Ctrl-C et TERM
  restent des interruptions immédiates. En 1.15.0 et 1.16.0, `--stop` tuait l'agent.
- **Jetons.** Une mesure absente sur un appel COUPÉ ou EN ÉCHEC (429, 529,
  crash, `TURN_TIMEOUT`, reviewer mort) n'est plus un plafond atteint : l'appel
  est compté (« incomplete total: N unmeasured call(s) »), affiché dans
  l'état, `runtime.state` (`tokens_unmeasured`) et le monitor (« +N? »), jamais
  effacé dans la session ; les rejeux bornés reprennent. Seul un appel ABOUTI
  sans mesure arrête encore (code 13). `MAX_TOKENS` est une limite entre appels
  sur des mesures publiées, pas une garantie de consommation réelle. Mesuré
  avant : un seul 429 avec `MAX_TOKENS` actif tuait la nuit.
- **Arrêt confirmé.** `STOP_TIMEOUT` (10 s) borne chaque `taskkill`/`kill` et sa
  confirmation. Un arrêt non confirmé (Windows sans `taskkill` utilisable, ou
  trop lent) écrit `logs/stop-unconfirmed` et sort en **18** : ni vérification,
  ni sauvetage, ni `--rescue`, ni relance tant que le marqueur existe ;
  `--confirm-stopped` le lève une fois les PID éteints. `--check`, `--stop`,
  `--stop-now` et `--pause` restent libres. Sous Git Bash, `timeout` est livré :
  le repli Bash ne sert qu'aux fonctions shell et aux machines sans `timeout`.
- **Verdict d'examen.** Décorations markdown, espaces et ponctuation finale
  tolérés ; il faut exactement UNE ligne de verdict dans la réponse terminale,
  sinon l'examen est indisponible — une contradiction, même décorée, est
  refusée ; pour Codex, seul le dernier message du dernier tour compte.
  `RETOUCHES 0` reste refusé.
- **Signal SANS-TEST** émis après le commit réellement livré, avec son SHA,
  aussi en commit parent (il était muet dans ce mode).
- **Identifiants de tâches** : regex awk sans intervalle `{n,m}` (awk BSD < 2019
  et mawk < 2020 le prenaient à la lettre) ; `lint.sh` le refuse désormais.
- **Reprise Codex** : contrat relevé hors ligne sur codex-cli 0.153.4 —
  `exec resume` accepte `-c`, `-m`, `--json`, refuse les options de premier
  lancement. `CODEX_EXTRA_ARGS` ne doit contenir ni `--sandbox`, ni `-C`, ni
  `-o`, ni `--output-schema`, ni `--color`, ni `-p` : refusés au préflight. Un
  avertissement « overrides ignored » du CLI à la reprise est relayé.
- Défauts conservés de 1.15.0 : `MAX_WALL_MINUTES=120` (0 exige
  `ALLOW_UNLIMITED=1`), `COMMIT_MODE=auto` (Codex ne commite pas, le parent le
  fait). Un `project.sh` antérieur à 1.15.0 hérite de ces défauts.
- Codes de sortie : 13 « plafond atteint, ou appel abouti sans mesure », 15 à
  18 documentés en tête de `loop.sh` et dans `--help`.

Les notes ci-dessous décrivent chaque version telle que livrée ; 2.0.0 modifie
le sens de `--stop` et la comptabilité des jetons décrits en 1.15.0 et 1.16.0.

### Durcissement de la version 1.16.0

Les reviews ne valident désormais que la réponse finale d'un appel réussi.
Une formule `AUDIT_VERDICT` dans une sortie d'outil, un flux interrompu ou un
processus en erreur ne vaut plus CLEAN. Si un examen de correction devient
indisponible, le dernier rapport exploitable est conservé intégralement dans
`BUGS.md`, puis commité ; un refus de commit conserve le rapport actif.

Les plafonds de coût et de jetons sont contrôlés avant **chaque nouvel appel**,
y compris une reprise ou le second reviewer. Une mesure de jetons manquante
empêche un nouvel appel quand `MAX_TOKENS` est actif. Le travail déjà produit
reste vérifié et sauvegardé si possible. Un appel déjà engagé peut dépasser le
plafond : il ne s'agit pas d'une limite de facturation imposée au fournisseur.

| Réglage | Défaut | Portée |
|---|---|---|
| `TURN_TIMEOUT` | 1800 s | Un appel modèle, réduit au temps de session restant |
| `VERIFY_TIMEOUT` | 1800 s | Une exécution de tests, découverte ou hook de vérification |
| `PREFLIGHT_TIMEOUT` | 30 s | Une sonde CLI/authentification ou commande STOP_APP |
| `WALL_MIN_SLICE` | 1 s | Sous ce reste de budget de session, la durée est déclarée ATTEINTE plutôt que de lancer un appel qui sera tué avant son premier événement — et facturé quand même. Le seuil rend aussi la décision déterministe : `elapsed` étant un entier de secondes, un budget inférieur à la seconde partait tantôt en code 14, tantôt en incident d'agent (code 7), selon le côté de la frontière de seconde. |

Ces délais doivent être strictement positifs. `timeout`/`gtimeout` est utilisé
avec arrêt forcé après deux secondes de grâce ; sans cet outil, un watchdog
Bash interrompt l'arbre de processus à l'échéance. La vérification et la
sauvegarde peuvent dépasser la durée de session, chacune restant bornée.

Le prompt Claude passe par stdin avec une courte instruction en argument,
selon le [contrat CLI documenté](https://code.claude.com/docs/en/cli-usage).
Le diff reste limité par `AUDIT_DIFF_MAX` pour contenir le contexte, et les
consignes renvoient au rapport complet si l'extrait est insuffisant.
`CONTEXT_POLICY=fail` contrôle aussi la consigne réellement préparée avant
appel. `CONTEXT_FILES=('doc avec espaces.md')` ajoute des lectures obligatoires
au capteur ; les fichiers AGENTS sont pris en compte. Ce capteur en octets
reste une estimation du parcours de lecture, pas de la fenêtre du modèle.

Un reviewer qui change HEAD, la branche, l'index ou crée des fichiers non
ignorés provoque un arrêt **17**, avec état conservé dans
`logs/review-integrity.block`. Inspecter le dépôt, résoudre les modifications,
puis retirer ce marqueur pour reprendre. Le sauvetage automatique est bloqué
tant qu'il existe. Des modifications suivies non indexées sont restaurées
comme auparavant, mais invalident le verdict de cet examen. Les sorties de
tests habituelles doivent être ignorées par Git dans le projet.

Le monitor ne télécharge plus le JSONL entier à chaque poll : le serveur gère
les plages d'octets 206/416. Les tâches sont contrôlées aussi par leurs
identifiants : remplacer une tâche par une autre à nombre de cases constant
est refusé. Aucune nouvelle dépendance n'est requise.

Version 1.15.0 : le monitor distingue les diagnostics stderr d'un échec de
tour, suit les audits suffixés Claude/Codex et affiche les outils Codex dès
leur démarrage. Les identifiants de sous-tâches (`T16.1`) sont reconnus dans
le TODO, le journal et l'attribution des tours, avec les deux fournisseurs.

Un avertissement `shell_snapshot` PowerShell ne prouve pas un arrêt : consulter
l'événement terminal (`result` pour Claude, `turn.completed`/`turn.failed` pour
Codex), le bilan du tour et `logs/runtime.state`. Une erreur d'accès à `.git`
reste un diagnostic distinct ; ne pas modifier les ACL sur la seule foi de
cet avertissement. Le harness transmet déjà `exec` au CLI Codex : un wrapper
doit relayer ses arguments sans ajouter une seconde sous-commande. Sous
Windows, `shift` dans un batch ne modifie pas `%*` ; un wrapper Bash peut
utiliser `exec codex "$@"` pour transmettre exactement les arguments reçus.

### Exploitation depuis la version 1.15.0

`COMMIT_MODE=auto` laisse Claude commiter et confie les commits Codex au
processus parent du harness. `COMMIT_MODE=harness` active aussi ce fonctionnement
avec Claude ; `agent` conserve l'ancien protocole. Un tour réussi laisse son
code, ses cases et son journal dans l'arbre. Le parent contrôle les fichiers
gelés, les tâches, les tests et les BOM avant de commiter ; une interruption
reste un sauvetage à relire. Le préflight essaie d'écrire une sonde temporaire
dans les métadonnées Git réelles, y compris celles d'un worktree, puis la retire.
Il ne modifie aucune ACL. Des hooks Git ou des permissions plus fines peuvent
encore refuser le commit : le travail est alors conservé et la campagne s'arrête.

Cette sonde mesure le **parent**, jamais l'agent — et l'agent Codex, lui, est
enfermé dans un bac à sable qui n'autorise l'écriture que sous son dossier de
travail. Dans un `git worktree` **lié**, `index.lock` vit dans les métadonnées du
dépôt principal, hors de ce dossier : `git add` y échoue en *Permission denied*,
et ni une racine d'écriture supplémentaire, ni un dossier autorisé en plus, ni une
ACL nominative n'y changent quoi que ce soit. Le préflight **refuse** désormais
cette combinaison (`COMMIT_MODE=agent`, Codex, worktree lié) au lieu de la laisser
découvrir après plusieurs tours dont pas un n'a été commité — `COMMIT_MODE=harness`,
le défaut de ce fournisseur, confie le commit au parent et règle le problème.

Symptôme voisin et plus insidieux : lorsque le bac à sable exécute l'agent sous un
autre compte que le propriétaire des fichiers, git refuse **toute** commande
(*detected dubious ownership*) et l'agent ne voit ni son statut ni son diff, sans
que rien ne le dise. Mesuré : un examinateur dans cet état a rendu « propre, 0
retouche » trois fois de suite ; le même, une fois `safe.directory` posé, a trouvé
des retouches réelles à chaque tour — dont un composant livré qu'aucun appelant
n'utilisait. Un examen aveugle qui approuve tout est pire qu'un examen absent.
`CODEX_GIT_SAFE_DIRECTORY=on` (le défaut) pose ce réglage dans l'environnement du
shell de l'agent, et rien d'autre : trois variables, aucune configuration git
modifiée sur la machine, rien qui survive au processus.

| Réglage | Comportement |
|---|---|
| `RESCUE_MAX=3` | Arrêt après des sauvetages successifs sur la même tâche ; les commits techniques ne réarment plus le compteur de progression. |
| `INFRA_FAILURE_MAX=3` | Arrêt `infrastructure_failure_repeated` pour une erreur répétée de création de `index.lock` refusée, détectée dans les erreurs d'outils Claude/Codex ou stderr. |
| `RESCUE_LOG_MODE=single` | Un seul commit de sauvetage, dette comprise, retrouvé par un identifiant dans son message. Le défaut `commits` conserve les deux commits historiques. |
| `MAX_WALL_MINUTES=120` | Limite par défaut. Pour supprimer coût, jetons **et** durée, il faut aussi `ALLOW_UNLIMITED=1`. |
| `CONTEXT_POLICY=fail` | Refuse de lancer un tour si le chemin de lecture dépasse `CONTEXT_BUDGET`. Le défaut `warn` conserve le signal sans blocage. |
| `PROVIDER_PREFLIGHT=auto` | Vérifie l'authentification si le CLI expose la commande ; `strict` refuse aussi un CLI qui ne permet pas ce contrôle ; `off` le désactive explicitement. |
| `project_preverify` (crochet de `project.sh`) | Assainit l'environnement avant **chaque** vérification, rejeu compris : workers de test zombies, serveurs de dev restés ouverts — la cause connue des FAUX ROUGES. Le préflight annonce désormais qu'elle n'est **pas** déclarée : l'avertissement existait, mais dans un commentaire de `project.sh`, là où on ne le relit plus une fois la campagne lancée — quatre arrêts injustifiés. Le crochet reste du ressort du projet : le moteur ne sait pas distinguer un lanceur de tests d'un serveur d'analyse d'IDE, et un filtre trop large ferait plus de dégâts que les zombies. |
| `project_on_exit` (crochet de `project.sh`) | Prévient un humain quand la session s'arrête : une campagne arrêtée à 3 h du matin (code 11, 7, 10…) ne le disait à personne. Appelée **une fois** à la sortie, après l'écriture de `runtime.state`, avec dans l'ordre : le code de sortie, la phase (`completed`, `stopped`, `failed`, comme `state=` dans `runtime.state`), le motif, la campagne (le « … » du titre de `TODO.md`, vide sans lui), la session (`MMJJ-HHMM`, celle de `loop.log`). Bornée par `PREFLIGHT_TIMEOUT` (30 s par défaut), sortie ajoutée à `logs/loop.log`, échec ou dépassement consigné en une ligne puis ignoré : elle ne change jamais le code de sortie et le verrou est rendu après elle, signal compris (Ctrl-C, TERM, `--stop-now`) ; un arrêt forcé (`kill -9`, `taskkill /F`) ne laisse rien jouer. Ne la déclenchent que les sessions qui ont pris le verrou — un lancement, `--reset`, y compris un préflight refusé ensuite ; jamais `--check`, `--stop`, `--stop-now`, `--pause`, `--rescue`, `--confirm-stopped`, `--archive-done`, ni un lancement refusé avant le verrou (verrou déjà pris, marqueurs 17 et 18). Elle tourne hors du proxy de sortie de l'agent (`ALLOWED_HOSTS` ne vise que ses commandes : un webhook n'a pas à y figurer) et sans la clé de `PAID_API_TASKS`. En chantier parallèle, le chef l'appelle une fois avec l'issue de la campagne (session : son lancement ; sortie dans `logs/parallel/parallel.log`) ; ses ouvriers, lancés avec `HARNESS_NO_ON_EXIT=1`, ne l'appellent pas. Exemple : `project_on_exit() { curl -fsS -m 10 -d "$4 : $2 (code $1) — $3" "$HARNESS_NOTIFY_URL" >/dev/null; }`, l'adresse venant de l'environnement. |
| ENGINE.manifest → `source` | Le préflight compare la version INSTALLÉE à celle de la source quand ce chemin est joignable, et annonce le retard (`⚠ engine 1.11.0 — the source is at 2.3.0`). Avant, la bannière disait « faithful copy of … » sans jamais comparer : on tournait deux versions majeures en arrière sans qu'un mot ne le dise. Source injoignable, il se tait. |
| `AGENT_PREFLIGHT_CMD`, `REVIEW_PREFLIGHT_CMD` | Commandes propres au projet pour vérifier la disponibilité sans génération ; un code non nul refuse le lancement. |
| `CODEX_GIT_SAFE_DIRECTORY=on` | Rend git visible à l'agent Codex quand son bac à sable l'exécute sous un autre compte que le propriétaire des fichiers. `off` le désactive ; un `shell_environment_policy` explicite dans `CODEX_EXTRA_ARGS` reste prioritaire. |
| `OPERATOR_CONFIG=isolate` | La configuration PERSONNELLE de l'opérateur reste hors des tours et des examens : mesuré sur un poste réel, une centaine de skills, dix hooks et vingt serveurs MCP chargés à chaque appel, et un examinateur Codex « en lecture seule » qui lisait le `SKILL.md` d'un plugin. Claude reçoit `--setting-sources project,local` (les réglages du projet hôte restent) et `--strict-mcp-config` ; Codex reçoit ce que son CLI sait faire, sondé au préflight sur `exec resume --help` et `features list` (`--ignore-user-config`, `--disable plugins`, `apps`, `hooks`) — un codex trop ancien est annoncé. `CODEX_DISABLED_MCP_SERVERS` ne passe plus quand la config n'est pas chargée. Codex prend alors son modèle par défaut : fixer `MODEL` et `AUDIT_MODEL`. `inherit` laisse tout entrer. |
| `CLAUDE_STRICT_MCP=auto` | Refuser l'USAGE d'un serveur MCP ne l'empêche pas d'être CHARGÉ : mesuré, dix serveurs montés et maintenus pendant les 780 s d'un tour, tous refusés nommément par `DISALLOWED`, dont un exposant près de 90 outils — payés en contexte à chaque tour **et** à chaque examen. `auto` ajoute `--strict-mcp-config` à l'invocation Claude en `OPERATOR_CONFIG=isolate`, et en `inherit` dès que `DISALLOWED` refuse un outil `mcp__*` : le projet a déjà dit qu'il n'en voulait pas. `on` / `off` tranchent à la main, et `off` est annoncé au préflight. C'est la seule prise côté Claude — le CLI n'a pas d'équivalent par serveur du `-c mcp_servers.X.enabled=false` de Codex. |

Le contrôle d'authentification utilise `codex login status` ou `claude auth status`,
sans imprimer les données du compte. Il ne garantit **pas** un solde de jetons,
ni la disponibilité future du service. Les quotas épuisés restent traités par
les reprises bornées. Un reviewer dont l'authentification échoue bloque avant
le premier tour ; aucun changement silencieux de fournisseur n'est effectué.

Les arguments natifs se configurent dans `project.sh` sous forme de tableaux
Bash, jamais sous forme d'une chaîne à découper :

```bash
CODEX_EXTRA_ARGS=(-c 'model_reasoning_effort="high"')
CODEX_REVIEW_EXTRA_ARGS=(-c 'model_reasoning_effort="medium"')
CODEX_WRITABLE_DIRS=('../assets partagés')
CODEX_DISABLED_MCP_SERVERS=(serveur_optionnel)
CLAUDE_EXTRA_ARGS=()
CLAUDE_REVIEW_EXTRA_ARGS=()
```

`AGENT_BIN` et `REVIEW_AGENT_BIN` restent uniquement des chemins d'exécutables.
Les tableaux sont appliqués au rôle correspondant ; les configurations Codex
sont conservées lors d'une reprise. Les racines supplémentaires utilisent la
configuration `sandbox_workspace_write.writable_roots`, compatible avec
`exec resume`, et ne sont jamais ajoutées au reviewer en lecture seule.
Les options passées doivent être acceptées par la version du CLI installée.

`--pause` finit le tour courant, vérifie et sauvegarde le travail vérifiable,
puis s'arrête sans nouveau tour. Le monitor affiche `pausing`. `--stop-now`
interrompt le processus d'agent de cette boucle et la boucle ; le travail reste
dans l'arbre et peut être repris par `--rescue`. `--stop` laisse l'agent finir puis
sort en code 130 sans vérifier le tour (une demande par fichier, sans signal) et le nettoyage d'un verrou orphelin. `--help` fonctionne
sans `project.sh`, sans journal et sans verrou.

Le serveur se lance par `python harness/monitor-server.py` (adapter le nom du
dossier). Il réserve un port libre par le système, affiche l'URL et écrit
`logs/monitor.state`. Le moteur reprend ce port dans `runtime.state` à sa
prochaine publication. `--port N` impose un port, sans tenter de le voler s'il
est occupé. Les accès ordinaires et les 404 attendus ne remplissent plus les logs.
Le monitor affiche les statistiques de la session courante par défaut et propose
« whole campaign ». Les alertes actives restent celles de la session courante.
Les fichiers optionnels absents sont réessayés avec un délai allant jusqu'à 60 s.

Codes supplémentaires : **15** infrastructure Git/commit refusée ou répétée ;
**16** contexte obligatoire hors budget en mode bloquant.

