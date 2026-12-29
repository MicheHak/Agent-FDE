# Journal des versions

## Non publié

### Ajouté

- Atelier : panneau latéral ouvert pendant la construction. L'arborescence se remplit, le fichier en cours s'écrit en direct (Markdown rendu, schémas Mermaid dessinés une fois le fichier terminé, code avec numéros de ligne), un curseur animé « FDE » va chercher chaque nouveau fichier puis suit le texte. Suivi de l'agent désactivable, exploration du dossier une fois prêt (« Explorer le dossier »). Flux `GET /api/sessions/{id}/build/events` : nouvelles trames `writing` (chemin, position, texte ajouté, fin), tirées du flux du modèle (`on_tool_input`), en mémoire seulement.
- Interface : finitions (marque, liste des projets avec l'état, messages du FDE avec avatar, zone de saisie, cartes, bandeau de progression animé), affichage mobile de l'atelier.
- Mode démonstration : documents plus longs, écrits au compte-gouttes pour montrer l'atelier.
- Indicateur de progression de la construction : champ `progress` dans la vue de session, bandeau animé (temps écoulé, étape N / max, fichiers écrits, barre estimée), état final « Dossier prêt » / « Erreur » avec reprise, alerte après 5 min sans activité ou connexion perdue.
- Estimation de progression par niveau : nombre de fichiers attendus moyen (POC 25, Équipe 50, Production 70), jamais inférieur aux fichiers obligatoires du blueprint ; « estimation dépassée » au-delà de 95 %.
- Validateur : règles V14 (compose `equipe`/`production` durci : `cap_drop: [ALL]`, `no-new-privileges`, `read_only: true`), V15 (événements du runbook présents dans le code), V16 (pas de `Bash(cat:*)`, `curl`, `wget`, `node`, `npm`, `npx`, `WebFetch`, `WebSearch` autorisés sans justification).
- Prompt de construction : section « Durcissement du dossier généré ».
- Diagrammes professionnels : section « Diagrammes » du prompt de construction (12 styles, chacun avec sa forme : pilule début/fin, hexagone agent, losange décision ou validation humaine, cylindre base, document, double bord système externe, parallélogramme entrée/sortie, délai ; flèches épaisse / simple / pointillée ; couleurs `classDef` écrites dans chaque schéma ; ligne « Légende » sous chaque schéma ; zoom `%% zoom: ID` sur une forme). Process mapping sans couloirs `subgraph`.
- Aperçu : thème Mermaid `base` aux couleurs de la grammaire (ajoutées si le fichier ne les définit pas), légende dessinée à partir des formes et des traits présents, formes à zoomer marquées d'un « + » et ouvertes sous le schéma (souris ou clavier).
- Validateur : règle V17 (dans `docs/02-process-mapping.md` et `docs/03-architecture.md`, chaque flowchart utilise les styles de la grammaire, définit leurs couleurs et est suivi d'une légende ; dans tous les `.md`, chaque zoom est un flowchart qui vise une forme du schéma précédent).
- Prompt de construction : section « Niveau poc » (aucun document hors plan, documents courts, observabilité réduite sans Langfuse ni OpenTelemetry, aucun mécanisme non demandé) ; le juge des évals de dossier ne compte plus le socle imposé à tous les niveaux comme une surcharge.
- Conception du système dans `docs/03-architecture.md` : modèle de données, interfaces et décisions à tous les niveaux ; exigences non fonctionnelles et pannes en `equipe` ; dimensionnement en `production`. Validateur : règle V23 (titres de ces sections présents selon le niveau).
- Contrôle de sortie obligatoire dans l'agent généré : `validate_output` (`app/guardrails.py`) vérifie par du code chaque réponse avant qu'elle parte, et les paramètres d'un outil qui envoie ou écrit à l'extérieur avant son exécution ; il refuse aussi les oublis (élément détecté par le code mais absent de la réponse) ; en cas d'échec, une nouvelle tentative puis `output_rejected`. Validateur : règle V24 (fonction définie dans `app/guardrails.py` et utilisée par un autre fichier de `app/`).
- Schéma d'architecture : le garde-fou d'entrée (entonnoir rouge, `guard`) et le contrôle de sortie (trapèze vert, `check`) y sont dessinés là où ils agissent ; deux styles ajoutés à la grammaire et à la légende de l'aperçu. Validateur : règle V25 (les deux formes présentes dans `docs/03-architecture.md`, hors zooms).
- Revue adverse élargie et active à tous les niveaux, POC et modifications comprises : le relecteur reçoit le brief validé et cherche aussi, du côté métier, les actions non codées, les cas du brief mal traités, les réponses fausses ou incomplètes, les pannes mal gérées et les tests qui ne prouvent rien (grille de 9 à 14 points). Chaque construction POC coûte au moins un appel de plus, avec une seule correction demandée au maximum (deux en équipe et production) ; un dossier livré avec des points bloquants restants est signalé dans le journal de construction ; `ADVERSARIAL_REVIEW=off` la désactive.
- Modèle du relecteur réglable à part : `MODEL_REVIEW` (défaut `claude-opus-5-6`). La construction passe de `claude-opus-5-5` à `claude-sonnet-5-6` (`MODEL_BUILD`), deux fois moins cher par token. `GET /api/config` et le manifeste du dossier indiquent aussi le modèle du relecteur. `claude-opus-5-6` exige la conservation des données 30 jours chez Anthropic.

### Corrigé

- Limite de dépenses atteinte ou crédit épuisé sur le compte Anthropic : l'application le dit et renvoie à la facturation, au lieu de « Erreur pendant la réponse. Réessayez. ».
- Entretien : après une question refusée faute de phrase, l'appel suivant se fait sans outils (`tool_choice: none`) : le modèle écrit sa phrase, puis repose sa question. Avant, il renvoyait souvent la même question muette jusqu'au dernier appel permis (jusqu'à 5 appels perdus par question). La description de `ask_user` demande la phrase dans le même message.
- Construction : une réponse coupée par la limite de tokens sans aucun appel d'outil rendu reçoit la note de troncature (« rien n'a été écrit, découpe le fichier ») au lieu de « Continue », qui laissait le modèle recommencer le même fichier trop long. `write_file` et le prompt de construction fixent la limite à environ 200 lignes par appel.
- Atelier : un fichier dont l'écriture est perdue (réponse coupée) disparaît de l'arborescence, ou revient à sa version enregistrée, au lieu de rester affiché « Enregistré » avec un texte incomplet. Nouvelle trame `writing` avec `dropped: true`.
- Entretien : plus de tour vide. Un appel `ask_user` sans aucune phrase pour l'utilisateur (seulement la ligne d'avancement, ou rien) est refusé et renvoyé au modèle, comme un message réduit à la ligne d'avancement ; au dernier appel permis du tour, il est accepté. Prompt de découverte : règle « Jamais de message vide », compteur de thèmes toujours sur 10.
- Sécurité (M1) : la limite de 5 tentatives par minute et par IP vaut aussi pour l'en-tête `X-Access-Token` des routes privées, qui permettait d'essayer des mots de passe sans limite. Les échecs de connexion et d'en-tête s'additionnent ; un en-tête absent ne compte pas.
- V16 ne signale plus les outils d'une option `--disallowedTools` placée après `--allowedTools` sur une ligne de commande shell coupée par un antislash : une nouvelle option ferme la liste.
- Revue adverse : si les corrections qu'elle demande épuisent le budget ou le nombre de tours, le dossier est livré tel quel quand il passe encore le validateur, au lieu de finir en erreur.
- V21 accepte tout script placé sous `tests/integration/`, comme le demande le prompt de construction.
- V18 ne plante plus sur un `docker-compose.yml` dont `deploy` ou `resources` n'est pas un objet.
- V16 ne signale plus les outils cités dans une liste d'outils interdits sur plusieurs lignes.

## 1.1.0 — 2026-12-09

### Ajouté

- Questions structurées pendant l'entretien : outil `ask_user` (choix unique, choix multiple, curseur, oui/non, jusqu'à 2 questions par message), événement SSE `ask`, rendu dans l'interface (« Autre… » pour une réponse libre) ; la réponse part comme message utilisateur « question : réponse ».
- Prompt de découverte réglé pour utiliser `ask_user`, faux client de démonstration adapté.

### Connu

- Évaluation d'entretien après réglage : ÉCHEC (D9 78 %, D1 sur P2) ; voir « Réglages des prompts » de `PROGRESS.md`.

## 1.0.0 — 2026-12-08

Première version. Pas encore vérifiée avec Docker ni avec l'API réelle (voir « Blocages » de `PROGRESS.md`) ; tag `v1.0.0` non posé.

### Ajouté

- Entretien de découverte en streaming, avec choix du niveau (POC, Équipe, Production) et brief validé.
- Construction du dossier en tâche de fond, validateur (règles V1 à V13), reprise après erreur et modification du dossier.
- API REST et SSE, accès par mot de passe, téléchargement du dossier en `.zip`.
- Interface web sans étape de build, aperçu Markdown et Mermaid, mode démonstration.
- Fichiers de déploiement Docker et Caddy, script de sauvegarde, intégration continue.
- Évaluations d'entretien et de dossier, revue de sécurité (`docs/securite.md`).
