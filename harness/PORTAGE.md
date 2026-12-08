# PORTAGE.md — intégrer le harness dans un projet d'accueil

> **Ce fichier est un prompt.** Il se donne tel quel à un agent, dans le dépôt
> qui doit accueillir le harness. Il n'y a rien à deviner : chaque étape dit
> quoi faire, et surtout **quelle preuve produire**. Une étape sans sa preuve
> n'est pas faite.
>
> Consigne à l'agent : **déroule les étapes 0 à 8 dans l'ordre**. Ne saute
> aucune preuve. N'invente aucune valeur. Aux étapes 7, arrête-toi et demande —
> les réponses ne sont pas dans le code.

<!-- # lint-ignore-begin : la règle 4 DOIT nommer le dépôt du moteur — c'est son adresse de remontée, pas une dépendance au projet hôte. -->
Le moteur est générique et portable (les deux règles absolues, cf. `MANUAL.md`).
Ce qui n'est pas générique vit dans **un seul fichier** : `harness/project.sh`.
L'essentiel de ce portage consiste à le remplir juste, et à le prouver.

Et il s'améliore par ce que tu vas trouver ici : **règle 4 — tout défaut,
échec ou comportement inattendu DU MOTEUR (pas de ton projet) ouvre une issue
GitHub sur MicheHak/harness-loop**, tout de suite, avant même d'essayer de le
contourner. Ce dépôt est public : l'issue décrit le défaut du moteur, jamais ton
projet (ni nom, ni code, ni donnée). Le corriger sur place serait perdu au prochain portage (règle 3).
Un portage réel est le meilleur banc du moteur : c'est là qu'on découvre ce
qu'aucun test ne montre. Ce que tu remontes est corrigé à la source et revient
dans ton projet à la mise à jour suivante.
<!-- # lint-ignore-end -->

---

## 0. Garde-fou — le harness est-il déjà intégré ici ?

**Si oui, ARRÊTE TOUT.** Ré-intégrer par-dessus écrase `project.sh` et la
campagne en cours, sans confirmation possible ensuite.

```bash
cd <racine du dépôt d'accueil>
[ -f harness/project.sh ] && bash -c '. harness/project.sh; echo "PROJECT_NAME=$PROJECT_NAME"'
basename "$PWD"
cat harness/logs/turns.tsv 2>/dev/null | wc -l   # 0 : aucun tour joué
```

Arrête et rends la main à l'humain si **l'une** de ces conditions est vraie :

- `PROJECT_NAME` est égal au nom du dossier courant → le harness est déjà réglé
  pour CE dépôt. Ce n'est pas un portage, c'est au mieux une **mise à jour du
  moteur**, qui se lance depuis le kit et **jamais** depuis le harness local
  (`--export` refuse d'écrire sur sa propre source) :

  ```bash
  bash <kit>/init.sh --export "$PWD/harness"
  ```

  Il remplace les fichiers du moteur et ne touche ni `project.sh`, ni la
  campagne, ni `logs/` — il annonce d'ailleurs ce qu'il a laissé en place.
- `harness/logs/turns.tsv` existe et n'est pas vide → une campagne a déjà tourné
  ici. Rien ne doit être réécrit sans décision humaine explicite.
- `harness/.lock` existe → une boucle tourne peut-être en ce moment. Lis
  `harness/.lock/info` (PID, branche, heure) et vérifie que le PID vit
  (`kill -0 <pid>`) avant quoi que ce soit ; verrou orphelin :
  `./harness/loop.sh --stop` le lève.

Si `PROJECT_NAME` désigne un **autre** projet, ce n'est pas un blocage : c'est
le cas de l'étape 1 (dossier copié en entier).

---

## 1. Purge — si le dossier a été copié en entier

`init.sh --export` ne livre que le moteur. Mais si quelqu'un a copié le dossier
`harness/` d'un autre projet, il embarque **la campagne de cet autre projet** :
`project.sh` pointant sur des chemins qui n'existent pas ici, `status.txt` à
`COMPLETE`, et des centaines de fichiers dans `logs/`. Le symptôme est immédiat
et trompeur — le préflight se plaint d'un *fichier protégé absent*, alors que le
vrai problème est que rien de ce dossier n'appartient à ce dépôt.

```bash
cd <racine du dépôt d'accueil>
rm -f  harness/SPEC.md harness/TODO.md harness/PROGRESS.md harness/DECISIONS.md \
       harness/BUGS.md harness/CLAUDE.md harness/prompt.md harness/project.sh \
       harness/status.txt harness/LESSONS.md harness/.project-id
rm -rf harness/logs
ls -A harness/
```

**Preuve à donner** : la sortie de `ls -A harness/`. Il doit rester exactement le
moteur — la liste `ENGINE_FILES` d'`init.sh` — `loop.sh`, `parallel.sh`,
`digest.py`, `report.py`, `report-test.py`, `egress-proxy.py`, `init.sh`, `lint.sh`, `fake-agent.sh`, `selftest.sh`,
`regression-tests.sh`, `monitor-selftest.cjs`, `monitor-server.py`,
`monitor-server-test.py`, `harness-monitor.html`, `README.md`, `MANUAL.md`,
`PORTAGE.md`, `CHANGELOG.md`, `SECURITY.md`, `LICENSE`, `VERSION`,
`.gitattributes` — les dossiers `templates/`, `ci/` et `assets/`, et
`ENGINE.manifest` si le dossier vient d'un `--export` — et rien d'autre.
`.project-id` est l'identité du projet d'ORIGINE : `init.sh` en pose une
neuve à l'étape suivante.

> `LESSONS.md` est l'historique des leçons du moteur, propre à son installation
> d'origine. Facultatif au portage : le supprimer ne perd rien d'exécutable.

---

## 2. `init.sh`, et la vérification de ce qu'il a posé

```bash
./harness/init.sh --name "<nom de la campagne>"
```

Il affiche la version du moteur et la pile détectée, écrit un `project.sh` de
proposition, dépose une campagne vierge, et installe les commandes Claude Code.

Deux choses à vérifier tout de suite, parce que leur absence ne se voit pas
autrement :

```bash
ls .claude/commands/
cat harness/logs/.gitignore
```

- `.claude/commands/` doit contenir **les neuf commandes** :
  `prepare-plan-to-harness-loop.md`, `start-harness-loop.md`,
  `harness-status.md`, `stop-harness-loop.md`, `finish-harness-campaign.md`,
  `new-harness-campaign.md`, `harness-update.md`,
  `harness-reset.md`, `harness-parallel.md`. Beaucoup de dépôts n'ont pas de `.claude/commands/`
  du tout : c'est `init.sh` qui le crée, et lui seul. Tant qu'il n'a pas tourné,
  aucune de ces commandes n'existe.
- `harness/logs/.gitignore` doit contenir `*`. Sans lui, les traces entrent dans
  le dépôt : l'arbre paraît sale à chaque tour, un sauvetage se déclenche à
  tort, et le garde-fou « aucun commit » devient **inerte**. Si des logs ont
  déjà été commités : `git rm -r --cached harness/logs`.

Une troisième, à faire au moment d'ajouter le harness à l'index : **les scripts
doivent être exécutables pour git, pas seulement sur le disque.** `init.sh` pose
le bit sur ce qu'il écrit, mais git ne le mémorise que si la plateforme le lui
rapporte — sous Windows, où `core.filemode` vaut `false` par défaut, il ne le
rapporte pas. Le premier commit enregistre alors les scripts en `100644`, et
**tout clone ultérieur sous Linux ou macOS reçoit des scripts non
exécutables** : `./harness/loop.sh` répond « Permission denied », et aucune
commande de ce document ne fonctionne. La panne frappe celui qui clone, pas
celui qui a commité — exactement comme celle des fins de ligne CRLF, que le
`.gitattributes` du moteur règle déjà (un `.gitattributes` ne peut pas porter le
bit d'exécution).

`--chmod` écrit le mode **dans l'index**, indépendamment de la plateforme : la
commande est donc la même, et sûre, sous Windows, macOS et Linux.

```bash
git add harness
git update-index --chmod=+x harness/*.sh
git ls-files -s harness | grep '\.sh$'
```

**Preuve à donner** : les trois sorties ci-dessus — la dernière doit afficher
`100755` sur chaque `.sh` — et la ligne de version affichée par `init.sh`.

---

## 3. Remplir `project.sh` — réglage par réglage, preuve par preuve

`init.sh` a écrit des **propositions**, pas des vérités. Reprends-les une par
une. Pour chacune, la preuve demandée est une commande réellement jouée et sa
sortie réelle — jamais « ça devrait marcher ».

### `TEST_CMD` — le réglage vital

Code de sortie 0 = tout vert. C'est ce qui vérifie chaque tour, autorise un
sauvetage, et tranche une revendication de fin de campagne.

```bash
. harness/project.sh
time bash -c "$TEST_CMD"
echo "code=$?"
```

**Preuve** : le code de sortie **et la durée**. La durée compte : elle est payée
**deux fois par tour** — une fois par l'agent qui vérifie son travail, une fois
par la boucle qui le re-vérifie. Une suite de trois minutes, c'est six minutes
par tour ; si c'est le cas, dis-le à l'humain (étape 7), il voudra peut-être un
sous-ensemble.

Si la suite est déjà rouge avant tout portage, **arrête-toi et signale-le** :
la boucle ne peut pas démarrer sur un dépôt rouge, elle n'aurait aucun repère.

### `COLLECT_CMD` + `COLLECT_PATTERN` — le garde-fou anti-triche

Le garde-fou le plus important est « ce compte ne descend jamais » : la triche
la plus fréquente d'un agent coincé est de supprimer le test qui le gêne. Une
ligne retenue par le motif doit valoir **exactement un test**.

- Motif trop large → il compte des lignes de build : compte gonflé, et un faux
  positif à chaque tour qui ne recompile pas.
- Motif trop étroit → il rend **0**, et le garde-fou est **désactivé**. C'est le
  cas dangereux : rien ne casse, tout paraît normal, et l'anti-triche est mort.

```bash
# 1. le compte de l'outil
./harness/loop.sh --check

# 2. le compte à la main, par un chemin INDÉPENDANT (compter les fichiers de
#    test et les cas qu'ils contiennent, ou lire le total qu'imprime le runner
#    en fin de suite)
```

**Preuve** : **les deux nombres**, côte à côte, et leur écart s'il y en a un.
Ne passe pas à la suite tant qu'ils ne concordent pas, ou tant que l'écart n'est
pas expliqué (par exemple : des cas paramétrés qui comptent pour un à la
collecte et pour dix à l'exécution — acceptable, mais à dire).

Quand lister proprement exige une compilation d'une minute, un `grep` sur les
fichiers de test est un compteur suffisant : ce qu'on veut détecter, c'est une
**suppression**, pas produire un inventaire exact.

### `TEST_PATHS_RE` et `CODE_PATHS_RE` — éprouvés sur les vrais chemins

`TEST_PATHS_RE` sert à trois choses : savoir quand recompter les tests,
retrancher les chemins de test du signal `SANS-TEST`, et **refuser un sauvetage
automatique quand un fichier de test a été supprimé**. Un motif qui ne
correspond pas à l'arborescence réelle rend ce dernier garde-fou muet.

```bash
. harness/project.sh
echo "— fichiers vus comme TEST :" ; git ls-files | grep -E "$TEST_PATHS_RE" | head -20
echo "— total :" ; git ls-files | grep -cE "$TEST_PATHS_RE"
echo "— fichiers vus comme CODE :" ; git ls-files | grep -E "$CODE_PATHS_RE" | head -20
echo "— total :" ; git ls-files | grep -cE "$CODE_PATHS_RE"
```

**Preuve** : les deux échantillons et les deux totaux. Vérifie que **tous** les
fichiers de test du dépôt tombent dans le premier (le total doit correspondre au
nombre réel de fichiers de test), et qu'aucun fichier de documentation ou de
configuration ne tombe dans le second.

C'est une **expression régulière** (ERE), pas un glob : une alternance `|`
passée par variable dans un motif de `case` ne s'évalue pas, et la version glob
rendait le comptage muet au lieu de le déclencher.

### `PROTECTED_FILES` — chaque fichier doit exister

L'objectif gelé, et le document de référence de la campagne s'il y en a un. Un
fichier listé mais absent fait **refuser le démarrage** — c'est le premier
message d'erreur d'un portage bâclé.

```bash
. harness/project.sh
for f in $PROTECTED_FILES; do [ -f "$f" ] && echo "ok   $f" || echo "ABSENT $f"; done
```

**Preuve** : cette sortie, sans aucun `ABSENT`.

### Fournisseur et permissions

Choisir `AGENT_BIN` et `AGENT_PROVIDER` explicitement. Claude applique la
denylist ci-dessous. Codex est lancé par l'adaptateur via `codex exec --json`,
en sandbox `workspace-write` pour l'exécution et `read-only` pour l'examen : la
denylist Claude n'est pas transposable et le préflight le signale. Sa politique
d'approbation vaut `never` : une capacité hors sandbox échoue explicitement au
lieu de suspendre silencieusement une campagne sans personne devant le terminal.

Pour une collaboration croisée, l'agent qui reçoit la demande de l'utilisateur
se déclare principal (`AGENT_PROVIDER`, `AGENT_BIN`) et lance avec
`COLLAB_MODE=cross-review`; `REVIEW_PROVIDER=other` sélectionne alors l'autre
fournisseur. `dual-review` fait examiner chaque livraison par les deux
fournisseurs. `solo` conserve un examen indépendant mais chez le fournisseur
principal (`REVIEW_PROVIDER` n'y sert pas). Les modes croisés exigent que les
deux CLI soient installés.

`OPERATOR_CONFIG=isolate` (le défaut) tient la configuration **personnelle** de
l'opérateur hors des tours et des examens : hooks, plugins, skills et serveurs
MCP de son poste. Claude reçoit `--setting-sources project,local
--strict-mcp-config` (les réglages du projet hôte restent) ; Codex reçoit ce que
SON CLI sait faire, sondé au préflight (`--ignore-user-config`, `--disable
plugins|apps|hooks`). Codex prend alors son modèle par défaut à lui : fixe
`MODEL` et `AUDIT_MODEL`. `inherit` laisse tout entrer — à réserver au projet
qui a besoin d'un serveur MCP ou d'un fournisseur réglé dans cette config.

`AGENT_PREFLIGHT_CMD` / `REVIEW_PREFLIGHT_CMD` remplacent la vérification
d'authentification du préflight par une commande du projet (code non nul =
lancement refusé) : pour un CLI enveloppé, ou un compte qu'`auth status` ne
voit pas.

**Preuve** : les lignes `operator config set aside` du préflight, ou la raison
d'un `inherit`.

### `DISALLOWED` — la barrière Claude, dépendante de la MACHINE

L'agent tourne en `--dangerously-skip-permissions` : le refus nominal est la
seule barrière. Une allowlist ne fait que pré-approuver, elle n'interdit rien.
Cette liste dépend de la **machine** autant que du projet : les serveurs MCP
branchés ici ne sont pas ceux d'ailleurs.

```bash
claude mcp list
```

**Preuve** : la sortie de `claude mcp list`, et la valeur finale de `DISALLOWED`.
Chaque serveur listé doit y figurer, préfixé de `mcp__`. Le préfixe se forme sur
le nom AFFICHÉ, chaque caractère hors `[A-Za-z0-9_-]` devenant `_` :
`claude.ai Mon Serveur` → `mcp__claude_ai_Mon_Serveur`. Si un serveur doit
rester autorisé, dis **lequel et pourquoi** — c'est une décision, pas un oubli.
En `OPERATOR_CONFIG=isolate`, aucun serveur n'est chargé : la liste reste la
barrière de `inherit`.

Côté Codex, `CODEX_DISABLED_MCP_SERVERS` coupe des serveurs en `inherit`. N'y
nomme que des serveurs déclarés sous `[mcp_servers.*]` dans sa `config.toml`,
pas ceux qu'apporte un plugin : Codex refuserait sa configuration à chaque
appel. Le préflight l'éprouve (`codex mcp list`, sans appel de modèle).

### `MODEL` — le réglage le plus cher, et le seul qu'on oublie

Vide, c'est le défaut du CLI qui décide : un choix que personne n'a fait, alors
que c'est le premier levier de coût d'une campagne (mesuré : 5,9 $ le tour sur
le modèle le plus capable, sur des dizaines de tours — le double d'un modèle de
palier inférieur, pour un travail souvent équivalent sur des tâches cadrées).

**Preuve** : la valeur retenue, et la raison. Un modèle de raisonnement haut de
gamme se justifie pour une campagne de conception ; pour un lot de corrections
guidées par un document, le palier en dessous suffit le plus souvent. Demande à
l'humain — c'est sa facture.

### `AUDIT_MODEL` — celui qui décide de la valeur de l'examen

Après chaque tour vérifié, un **second agent** relit le diff et rend un verdict ;
ses retouches deviennent la tâche du tour suivant (voir *L'examen de chaque tour*
dans `MANUAL.md`). Il tourne sur `AUDIT_MODEL`, et le laisser vide fait tourner
l'examinateur sur le même modèle que le rédacteur — ce qui lui fait hériter des
mêmes angles morts, et signer à peu près tout.

**Preuve** : la valeur retenue, et la raison. Un modèle du palier en dessous
suffit largement à relire un diff, et l'examen coûte alors une fraction du tour
qu'il vérifie. `AUDIT=0` coupe l'examen — c'est aussi ce qui rend à une campagne
déjà en cours le comportement exact qu'elle avait avant la v1.7.0.

### `STOP_APP`, `BUILD_CMD`, `PROJECT_NOTES`, `COMMIT_PREFIX`, `FINISH_HINT`

- `STOP_APP` : `true` s'il n'y a pas d'application qui verrouille ses propres
  fichiers pendant un build. C'est la seule dépendance potentielle à PowerShell.
- `BUILD_CMD` : facultatif, uniquement cité dans la consigne de l'agent.
- `PROJECT_NOTES` : court. C'est payé **à chaque tour**. Pour un texte de
  plusieurs lignes, l'écrire avec `if [ -z "${PROJECT_NOTES:-}" ]; then … fi` et
  **jamais** avec `${PROJECT_NOTES:-…}` — une apostrophe dans le `word` d'un
  `${var:-word}` ouvre une chaîne qui avale le `}` et casse le fichier en
  silence.
- `COMMIT_PREFIX` : le préfixe des commits que la **boucle** écrit elle-même,
  à ranger dans la convention de commit du dépôt.
- `FINISH_HINT` : ce qu'il faut penser à refaire une fois la campagne finie.

### `BOM_REQUIRED_FILES` — seulement si ce dépôt-là a le problème

Ne le remplis **que** si ce dépôt a réellement des fichiers qui cassent sans
BOM UTF-8. Laisser vide désactive proprement la garde. Ne recopie jamais la
valeur d'un autre projet : elle ferait échouer la campagne (code 8) sur des
fichiers qui n'existent pas ici.

---

## 4. La chasse à la seconde suite

**C'est le défaut de portage le plus grave, et il ne se voit nulle part.** Le
harness n'a qu'un `TEST_CMD`. Sur un dépôt qui héberge deux suites, un
`TEST_CMD` mono-suite valide des tours qui cassent l'autre moitié du dépôt, en
silence — la boucle ne joue que ce qu'on lui a donné, et elle ne peut pas
deviner qu'il manque quelque chose.

`init.sh` cherche les signatures d'autres piles dans les sous-dossiers et écrit
son avertissement dans le `project.sh` généré. **Vérifie quand même à la main** :
il ne connaît que les fichiers-signature usuels.

```bash
git ls-files | grep -iE '(^|/)(package\.json|pubspec\.yaml|composer\.json|pom\.xml|build\.gradle|pyproject\.toml|setup\.py|requirements\.txt|go\.mod|Cargo\.toml|.*\.csproj|Gemfile|Makefile)$'
git ls-files | grep -icE '_test\.|\.test\.|\.spec\.|(^|/)tests?/'
```

Regarde aussi les **scripts de test déclarés** : un `"test":` dans chaque
`package.json`, une cible `test` dans chaque `Makefile`, un job de test dans
`.github/workflows/`. Un runner qui apparaît dans la CI mais pas dans `TEST_CMD`
est une seconde suite.

Si tu en trouves une, **compose** :

```bash
TEST_CMD="<suite 1> && ( cd <chemin> && <suite 2> )"
COLLECT_CMD="{ <collect 1> ; <collect 2> ; }"
TEST_PATHS_RE="<motif 1>|<motif 2>"
CODE_PATHS_RE="<motif 1>|<motif 2>"
```

Trois points à vérifier, chacun par une preuve :

1. **Le `&&` chaîne bien les codes de sortie.** Si la suite 1 rougit, la suite 2
   n'est pas jouée et le code est celui de la 1 ; si la 1 passe et la 2 rougit,
   le code est celui de la 2. Dans les deux cas, non nul.
   **Preuve** : casse volontairement un test de chaque suite, l'un après
   l'autre, et montre les deux codes de sortie non nuls. Puis rétablis.
2. **`COLLECT_PATTERN` retient exactement une ligne par test des DEUX sorties.**
   C'est le piège : un motif calibré sur la première suite peut ne rien retenir
   de la seconde, et le compte serait celui d'une seule.
   **Preuve** : le compte de chaque suite séparément, et le compte de
   `./harness/loop.sh --check` — il doit être leur **somme**.
3. **`TEST_PATHS_RE` couvre les deux arborescences.**
   **Preuve** : `git ls-files | grep -cE "$TEST_PATHS_RE"` doit compter les
   fichiers de test des deux côtés.

Si la composition n'est pas possible ou pas souhaitable, **c'est une question
pour l'humain** (étape 7) — pas une décision à prendre seul. Une campagne qui
ne vérifie qu'une moitié du dépôt doit être un choix explicite, écrit dans
`SPEC.md`.

---

## 5. Réécrire `harness/CLAUDE.md` pour ce projet

Ce fichier est **relu par l'agent à chaque tour** : chaque octet est payé
autant de fois qu'il y a de tours. Il doit être **maigre**, et ne contenir que
ce qui est propre à ce dépôt-ci.

Le gabarit posé par `init.sh` est un point de départ. Ce qu'il doit dire :

- ce que pilote ce dossier, en deux lignes ;
- un renvoi à `MANUAL.md` pour le moteur (portage, invariants, codes de sortie,
  banc) — **ne recopie rien de `MANUAL.md` ici** ;
- les deux règles absolues, en rappel court ;
- les commandes de lancement ;
- **les pièges propres à CE dépôt** : ce qui doit être arrêté avant un build,
  ce qui verrouille des fichiers, un outil hors PATH, un service à démarrer ;
- ce qu'il restera à faire à la main à la fin de la campagne.

**Ne recopie jamais le `CLAUDE.md` d'un autre projet.** Ses pièges sont les
siens ; ici ils seraient au mieux du bruit payé à chaque tour, au pire des
instructions fausses. Si tu ne sais pas quoi mettre dans « les pièges », mets
une ligne honnête : « aucun piège d'environnement connu à ce jour ».

**Preuve** : la taille du fichier (`wc -c harness/CLAUDE.md`) et son plan. Au
delà de ~4 Ko, justifie chaque section.

---

## 6. Les trois vérifications, sorties montrées

Dans cet ordre. Chacune doit passer, et **tu montres la sortie** — pas un
résumé.

```bash
./harness/lint.sh          # les deux règles absolues : générique, portable
./harness/loop.sh --check  # préflight : outils, campagne, compte de tests, version
./harness/selftest.sh      # le banc : le moteur, avec un faux agent, sans quota
```

- `lint.sh` : code 0. S'il rougit, **répare** — ne désactive pas le contrôle.
- `loop.sh --check` : doit afficher `✔ preflight ok`, la **version du moteur**,
  et le **nombre de tests découverts**. Ce nombre est celui vérifié à l'étape 3.
  Avant la première session, `--check` le **scelle lui-même** dans `SPEC.md`
  (à la place de « à mesurer (…) ») et le commite si le fichier était propre —
  sinon il dit « COMMIT it » : fais-le avant de lancer.
  Tout `⚠` affiché ici est un garde-fou **inactif** : note-le pour l'étape 8.
- `selftest.sh` : tous les cas au vert. Il monte des dépôts git jetables et ne
  touche pas à ce dépôt. S'il échoue, le moteur est cassé ou incomplètement
  copié : ne lance rien tant que ce n'est pas réglé.

---

## 7. Les questions à poser à l'humain — AVANT de lancer quoi que ce soit

Ces réponses ne sont pas dans le code. **Arrête-toi et demande.**

1. **L'objectif de la campagne.** `SPEC.md` (l'objectif gelé, avec des critères
   d'acceptation vérifiables **par une commande**, pas par un jugement) et
   `TODO.md` (les tâches, ordonnées, une par tour, chacune autoportante et
   prouvée par un test qui échoue sans elle).
   **Il est interdit de les écrire sans réponse.** Une campagne lancée sur un
   objectif inventé consomme du quota pour produire du travail que personne n'a
   demandé — et `SPEC.md` est gelé par empreinte : il ne se corrige pas en route.
2. **La branche et la politique de commit.** Sur quelle branche ? Certains
   dépôts **interdisent `git add -A`** (fichiers générés, secrets locaux, gros
   binaires) : le sauvetage de la boucle commite avec `git add -A`, il faut le
   savoir avant. Quelle convention de message (`COMMIT_PREFIX`) ? Le harness
   lui-même doit-il être commité ou rester hors du dépôt ?
   Rappel utile : **une campagne se mène sur une branche dédiée**, créée avant
   de lancer — la boucle commite sans relecture humaine.
3. **Le périmètre exact de `TEST_CMD` si plusieurs suites coexistent** (étape 4).
   Les deux, ou une seule assumée ? Si une seule : laquelle, et pourquoi — la
   réponse va dans `SPEC.md`, pas dans un commentaire.
4. Accessoirement, si la suite est lente (étape 3) : accepte-t-il de la payer
   deux fois par tour, ou veut-il un sous-ensemble ?

---

## 8. Rapport final — les garde-fous actifs, et les inactifs

Termine par ce tableau, rempli avec les valeurs **réelles** relevées. Un
garde-fou inactif n'est pas une faute : c'est une information, et elle doit être
visible. Ce qui est une faute, c'est de le laisser inactif sans que personne le
sache — une campagne peut se dérouler « parfaitement » avec l'anti-triche inerte.

| Garde-fou | Réglage | État | Motif si inactif |
|---|---|---|---|
| Objectif gelé (code 2) | `PROTECTED_FILES` | actif / **inactif** | vide ⇒ rien n'est gelé |
| Tests jamais supprimés (code 3) | `COLLECT_CMD` + `COLLECT_PATTERN` | actif / **inactif** | commande vide, ou compte = 0 |
| Tâches jamais effacées (code 4) | `TODO.md` | actif / — | |
| Suite rejouée à chaque tour (code 11) | `TEST_CMD` | actif / — | vide ⇒ le préflight refuse |
| Sauvetage d'un arbre sale | `TEST_CMD` + `TEST_PATHS_RE` | actif / **inactif** | motif qui ne colle pas à l'arborescence |
| Permissions de l'agent | `AGENT_PROVIDER` + `DISALLOWED` ou sandbox Codex | actif / **inactif** | fournisseur non choisi ou barrière non vérifiée |
| BOM UTF-8 (code 8) | `BOM_REQUIRED_FILES` | actif / **inactif** | vide ⇒ normal si le dépôt n'a pas ce piège |
| Plafond de coût (code 10) | `MAX_COST` | actif / **inactif** | 0 ⇒ aucun plafond |
| Plafond de jetons (code 13) | `MAX_TOKENS` | actif / **inactif** | 0 ⇒ aucun plafond ; à privilégier avec un abonnement Codex |
| Durée de session (code 14) | `MAX_WALL_MINUTES` | actif / **inactif** | 0 ⇒ aucune limite temporelle globale |
| Poids du chemin de lecture | `CONTEXT_BUDGET` | actif / **inactif** | 0 ⇒ capteur coupé |
| Examen de chaque tour | `AUDIT` + `AUDIT_MODEL` | actif / **inactif** | 0 ⇒ personne ne vérifie que les tâches sont FAITES ; `AUDIT_MODEL` vide ⇒ examinateur aux angles morts du rédacteur |
| Couverture des deux suites | `TEST_CMD` composé | actif / **inactif** | une seule suite jouée (étape 4) |

Ajoute, en clair :

- la **version du moteur** (`harness/VERSION`, telle qu'affichée par
  `loop.sh --check`) ;
- la **pile détectée** et si elle a dû être corrigée à la main ;
- le **compte de tests** de départ (il sert de critère d'acceptation à la
  campagne suivante : « la suite reste > N ») ;
- la **durée de `TEST_CMD`**, et son double, qui est le coût par tour ;
- ce qui reste **en attente de réponse humaine**.

Puis, et seulement alors : `./harness/loop.sh` — ou la commande de lancement
de l'agent interactif utilisé.
