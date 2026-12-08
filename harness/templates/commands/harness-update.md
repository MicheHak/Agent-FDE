---
description: Met à jour le MOTEUR du harness depuis sa source (celle inscrite dans ENGINE.manifest), en sauvant d'abord la campagne en cours
argument-hint: "[chemin ou adresse d'une source de rechange, si le manifeste n'en donne aucune d'atteignable]"
---

Tu mets à jour le moteur du harness. Source de rechange proposée : `$ARGUMENTS`
(vide = celle du manifeste).

Deux invariants gouvernent toute cette commande :

- **Le moteur se remplace, la campagne se garde.** `init.sh --export` ne copie
  que le moteur ; `SPEC.md`, `TODO.md`, `PROGRESS.md`, `DECISIONS.md`,
  `BUGS.md`, `CLAUDE.md`, `prompt.md`, `project.sh`, `status.txt`, `LESSONS.md`
  et `logs/` lui appartiennent au projet et restent en place.
- **L'adresse de la source est une donnée, pas une constante.** Elle se lit
  dans `@@HARNESS@@/ENGINE.manifest`. Ne l'écris jamais en dur : le harness ne
  nomme aucun dépôt (règle 1).

## 0. Situer l'installation

- `@@HARNESS@@/ENGINE.manifest` absent : **cette installation EST la source**.
  Il n'y a rien à tirer d'ailleurs — dis-le, et renvoie vers un simple
  `git pull` suivi de `./@@HARNESS@@/lint.sh && ./@@HARNESS@@/selftest.sh`.
  Arrête-toi là.
- Présent : lis-en les trois en-têtes — `# version`, `# source` (le chemin sur
  la machine qui a produit ce kit) et `# remote` (l'adresse du dépôt). Note
  aussi `cat @@HARNESS@@/VERSION` : c'est la version d'AVANT, celle que tu
  compareras à la fin.

## 1. Sauver ce qui est armé — avant de toucher au moteur

Remplacer `loop.sh` sous une boucle qui tourne, c'est changer le moteur d'une
voiture en marche. Dans l'ordre :

- `@@HARNESS@@/.lock` présent : lis `@@HARNESS@@/.lock/info` (`pid=`, `depuis=`,
  `branche=`) et teste `kill -0 <pid>`. Vivante : **n'update rien**. Explique
  ce qui tourne depuis quand, et propose `/stop-harness-loop` — la boucle sort
  proprement dès que le tour en cours a rendu la main, jamais au milieu d'un
  commit. Reprends cette commande ensuite. Verrou orphelin :
  `./@@HARNESS@@/loop.sh --stop` le lève.
- `git status --porcelain` sale : un tour a été coupé. `./@@HARNESS@@/loop.sh
  --rescue` commite le travail si et seulement si les tests sont verts, sans
  consommer de quota. Tests rouges : ne commite rien, laisse le chantier — le
  premier tour de la prochaine session sait le reprendre.
- Note l'état de la campagne pour le bilan : cases cochées / total de
  `@@HARNESS@@/TODO.md`, et `@@HARNESS@@/status.txt`.
- **Commite le harness** : `git add @@HARNESS@@ && git commit -m "harness :
  état avant mise à jour du moteur"`. C'est le point de retour : si la nouvelle
  version se comporte mal, `git checkout -- @@HARNESS@@/` rend l'ancienne.
  Les journaux, eux, ne sont pas dans git — mais `--export` n'y touche pas.

## 2. Atteindre la source

Deux cas, dans cet ordre de préférence.

- **`# source` existe sur cette machine** et c'est un dépôt git : le mettre à
  jour sans fusion implicite — `git -C "<source>" pull --ff-only`. Vérifie
  d'abord `git -C "<source>" status --porcelain` : une source **sale** est un
  problème, `--export` estampille alors la version d'un suffixe qui dit
  « modifiée localement », et personne ne saura plus quel moteur tourne ici.
  Dis-le et demande quoi faire plutôt que d'exporter en douce.
- **Sinon** (machine différente, chemin disparu) : cloner `# remote` — ou
  `$ARGUMENTS` s'il en donne un autre — dans un dossier jetable hors du projet,
  en profondeur 1. Puis **trouver le dossier du moteur dans le clone** : c'est
  celui qui contient à la fois `loop.sh`, `init.sh` et `VERSION`. Ne devine pas
  son nom, cherche-le.
- Aucune des deux voies : dis-le franchement et arrête-toi. Il n'y a pas de
  repli — inventer une adresse propagerait un moteur inconnu.

Avant d'exporter, regarde ce que tu vas prendre : `cat "<source>/VERSION"` et
`git -C "<source>" log --oneline -5`. Si la version est identique à celle notée
au §0, il n'y a rien à faire — dis-le et arrête-toi.

## 3. Remplacer le moteur

    bash "<source>/init.sh" --export "$PWD/@@HARNESS@@"

Il détecte l'installation existante, remplace les fichiers du moteur et les
dossiers `templates/` et `ci/`, repose les bits exécutables, réécrit `VERSION`
et `ENGINE.manifest`, et **laisse intacts** les fichiers de campagne et `logs/`.
Sa sortie liste explicitement les deux groupes : lis-la, c'est la preuve.

⚠ **N'appelle jamais `init.sh --force` dans le projet.** Il réécrit `project.sh`
et tous les fichiers de campagne. C'est la façon la plus rapide de perdre une
campagne en croyant la mettre à jour.

## 4. Ce que l'export ne fait pas — la vraie part du travail

`--export` ne touche qu'au moteur. Quatre choses lui échappent, et chacune peut
laisser le harness à moitié à jour, sans que rien ne le signale :

- **Les commandes.** Les gabarits à jour arrivent bien dans
  `@@HARNESS@@/templates/commands/`, mais `.claude/commands/` n'est pas touché.
  Une seule commande les remet toutes à jour — celles qui manquent ET celles qui
  existent déjà :

  ```bash
  ./@@HARNESS@@/init.sh --commands-only
  ```

  Elle ne lit ni n'écrit aucun fichier de campagne. Ne supprime PAS les fichiers
  pour forcer leur réinstallation : `init.sh` nu peut refuser de démarrer, et
  ils resteraient supprimés.
- **`prompt.md`.** C'est un fichier de campagne, donc conservé — mais c'est lui
  qui dicte la procédure du tour, et une version de moteur peut en attendre une
  autre. Compare `@@HARNESS@@/prompt.md` au gabarit neuf
  `@@HARNESS@@/templates/prompt.md` (`diff`), et porte à la main ce qui relève
  de la procédure, sans écraser ce qui relève de la campagne.
- **`project.sh`.** Conservé lui aussi, donc il lui manquera tout réglage
  apparu depuis. Pour les voir : générer un `project.sh` neuf dans un dossier
  jetable (un `init.sh` dans un dépôt git vide) et le comparer au tien. Ajoute
  les clés manquantes ; ne remplace pas le fichier.
- **`CLAUDE.md` du harness.** Même raisonnement que `prompt.md` : comparer au
  gabarit, porter à la main.

## 5. Vérifier, dans cet ordre

1. `./@@HARNESS@@/lint.sh` — les trois règles. La règle 3 doit repasser au vert :
   elle prouve que cette copie correspond à nouveau, fichier par fichier, à la
   source dont elle vient. Si elle reste rouge, c'est qu'un fichier du moteur
   avait été modifié ICI : le changement vient d'être écrasé, et il faut le
   reporter à la source (le commit du §1 le contient encore).
2. `./@@HARNESS@@/selftest.sh` — le banc, faux agent, aucun quota, aucun réseau.
   Il valide le moteur neuf sur cette machine, ce que l'intégration continue de
   la source ne fait que sur la sienne.
3. `./@@HARNESS@@/loop.sh --check` — le préflight sur la vraie campagne. C'est
   lui qui dira si un réglage manquant de `project.sh` (§4) bloque le démarrage.
4. `cat @@HARNESS@@/VERSION` — la version d'après, à comparer à celle du §0.

Rouge à l'une de ces étapes : **ne relance pas la boucle**. Le retour arrière
est `git checkout -- @@HARNESS@@/`, qui rend exactement l'état commité au §1.

## 6. Rendu

Version avant → après, ce que la source a apporté (les titres des commits lus au
§2), les fichiers remplacés et ceux laissés intacts, le résultat des quatre
vérifications, et la liste de ce qui reste à porter à la main (§4). Si une
campagne a été arrêtée au §1, rappelle qu'elle reprend exactement où elle en
était par `/start-harness-loop`, et redonne son avancement.
