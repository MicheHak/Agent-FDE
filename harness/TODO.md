# TODO — campagne « agent-fde »

> Une ligne-case = une tâche = un tour. L'ORDRE est contractuel : il encode les
> dépendances. L'agent coche, ajoute des sous-tâches, mais ne supprime jamais
> une ligne (la boucle s'arrête en code 4 si le compte baisse).
> **Une case se coche TELLE QUELLE** : jamais de bilan ajouté dans la case —
> le compte rendu va dans `PROGRESS.md` et le message de commit. Chaque tour
> futur relit ce fichier : le garder maigre.
>
> Une bonne tâche est **autoportante** (elle se comprend sans contexte),
> **vérifiable dans le tour même** par un test qui échoue sans elle, et **assez
> petite** pour tenir en une vingtaine d'appels d'outils. Ce qui ne rentre pas
> dans ce moule va dans `BUGS.md`, pas ici.
>
> ⚠ Une tâche ne laisse **jamais la suite rouge** derrière elle : la preuve (le
> test qui échoue) et le correctif qui la verdit tiennent dans la MÊME tâche.
> Un tour qui commite une suite rouge est traité comme une régression — le tour
> suivant doit la réparer avant de prendre une nouvelle case, et deux tours
> rouges d'affilée arrêtent la campagne.
>
> **`[P]`** sur une case = parallélisable : un groupe CONTIGU de cases `[P]`
> peut être mené de front par `./harness/parallel.sh N` (un `git worktree` par
> tâche, intégration séquentielle vérifiée). Ne marquer `[P]` que des tâches
> réellement INDÉPENDANTES — ni le même fichier, ni l'une qui suppose l'autre :
> deux tâches `[P]` qui se touchent partent en conflit et sont repayées. Une
> case sans `[P]` reste une barrière : tout ce qui la précède s'intègre avant.

- [x] **[E0]** Réaliser l'étape 0 « Socle du dépôt » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-00: Socle du dépôt »
- [x] **[E1]** Réaliser l'étape 1 « Configuration, logs, stockage » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-01: Configuration, logs, stockage »
- [x] **[E2]** Réaliser l'étape 2 « Chemins sûrs et outils de fichiers » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-02: Chemins sûrs et outils de fichiers »
- [x] **[E3]** Réaliser l'étape 3 « Blueprints et validateur » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-03: Blueprints et validateur »
- [x] **[E4]** Réaliser l'étape 4 « Client LLM et faux client » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-04: Client LLM et faux client »
- [x] **[E5]** Réaliser l'étape 5 « Moteur Découverte » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-05: Moteur Découverte »
- [x] **[E6]** Réaliser l'étape 6 « Moteur Construction » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-06: Moteur Construction »
- [x] **[E7]** Réaliser l'étape 7 « API REST et SSE » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-07: API REST et SSE »
- [x] **[E8]** Réaliser l'étape 8 « Front web » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-08: Front web »
- [x] **[E9]** Réaliser l'étape 9 « Docker, CI, sauvegarde » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-09: Docker, CI, sauvegarde »
- [x] **[E10]** Réaliser l'étape 10 « Essai réel (clé API) » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-10: Essai réel (clé API) » — NÉCESSITE ANTHROPIC_API_KEY : si absente, noter « en attente de clé » dans PROGRESS.md et cocher la case (voir BUGS.md)
- [x] **[E11]** Réaliser l'étape 11 « Évaluations d'entretien » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-11: Évaluations d'entretien » — NÉCESSITE ANTHROPIC_API_KEY : si absente, noter « en attente de clé » dans PROGRESS.md et cocher la case (voir BUGS.md)
- [x] **[E12]** Réaliser l'étape 12 « Évaluations de dossier » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-12: Évaluations de dossier » — NÉCESSITE ANTHROPIC_API_KEY : si absente, noter « en attente de clé » dans PROGRESS.md et cocher la case (voir BUGS.md)
- [x] **[E13a]** Étape 13, point 1 : `docs/securite.md`, menaces M1 à M11 avec preuve, vérifiées par test
- [x] **[E13b]** Afficher sous la saisie du premier message le texte de specs/08 « Évitez de coller des données personnelles réelles : anonymisez vos exemples. » (absent du front), avec test e2e
- [x] **[E13c]** Part sans clé de l'étape 11 : `evals/run_interview_evals.py` et `tests/test_interview_evals.py` (D1 à D9 sans API)
- [x] **[E13d]** Part sans clé de l'étape 12 : `evals/run_dossier_evals.py` (X1 à X6), testé avec le faux client
- [x] **[E13e]** Étape 13, point 2, sans Docker : tests redémarrage → reprise, sauvegarde → restauration, purge
- [x] **[E13f]** Étape 13, points 3 et 4 : README final et `CHANGELOG.md` 1.0.0
- [x] **[E13g1]** Part sans Docker de E13g : checklist de specs/13 (preuve ou écart par ligne) et vérifications locales
- [x] **[E13g]** Étape 13, points 5 et Vérifier : checklist de specs/13 dans le PROGRESS.md racine (tag `v1.0.0` laissé à l'humain)
- [x] **[E13]** Réaliser l'étape 13 « Durcissement, documentation, livraison » de specs/12-plan-de-realisation.md : Lire, Produire, Faire, Tests, puis toutes les commandes Vérifier au vert ; commit « etape-13: Durcissement, documentation, livraison » — traite aussi tout ce qui ne demande pas de clé des étapes 10 à 12 laissées en attente
- [x] **[E13h]** Après E10 à E12 réelles : reporter les mesures dans la section « Coûts constatés » du README et cocher, avec preuve, les lignes de la checklist de specs/13 du PROGRESS.md racine qui dépendaient de la clé (écart sinon) ; commit « etape-13: mesures réelles et checklist finale »
- [x] **[E12b]** Évaluer le seul niveau `production` avec le vrai modèle (`python evals/run_dossier_evals.py --levels production --max-tokens-total 5000000`, un seul lancement, écrire le .tokens ; au plus 1 reprise si le réseau coupe) : consigner le résultat, les tokens et la durée dans le PROGRESS.md racine (Consommation de tokens), compléter « Coûts constatés » du README, mettre à jour la checklist de specs/13 ; si les seuils ne sont pas atteints, suivre le plan (a, b, c) dans la limite du plafond restant, sinon documenter le blocage ; commit « etape-12: évaluation du niveau production »
- [x] **[F1]** Backend des questions structurées : nouvel outil de découverte `ask_user` (1 ou 2 questions ; type `single`, `multi`, `scale` ou `yesno` ; `options` pour single/multi ; `min`, `max`, `step`, `unit` pour scale ; `allow_other` vrai par défaut) défini dans un fichier de ressources propre (le test de synchro des specs doit rester vert), validé côté serveur (entrée invalide = tool_result d'erreur au modèle), qui termine le tour du FDE ; nouvel événement SSE `ask` ; questions conservées dans la session pour être réaffichées au rechargement ; faux client capable d'émettre `ask_user` ; tests unitaires et API. Évolution demandée par l'humain, HORS specs gelées : ne pas modifier specs/, consigner l'écart dans « Écarts aux specs » du PROGRESS.md racine (nouvel outil et nouvel événement assumés, identifiants existants inchangés). Commit « evolution-01: questions structurées (backend) »
- [x] **[F2]** Front des questions structurées : afficher `ask` sous le message du FDE — single = boutons, multi = cases + « Valider », scale = slider avec valeur et unité affichées, yesno = deux boutons, option « Autre… » qui ouvre le champ texte ; la réponse part comme message utilisateur lisible (« <question> : <réponse> », une ligne par question) ; widgets désactivés une fois répondu ou si l'utilisateur tape librement ; clavier et mobile utilisables, charte UI respectée, DOMPurify inchangé ; tests e2e (un par type) et captures dans docs/captures/. Évolution demandée par l'humain, HORS specs gelées : ne pas modifier specs/, consigner l'écart dans « Écarts aux specs » du PROGRESS.md racine (nouvel outil et nouvel événement assumés, identifiants existants inchangés). Commit « evolution-02: questions structurées (front) »
- [x] **[F3]** Prompt et essai réel : régler backend/app/prompts/discovery-system.md pour que le FDE utilise `ask_user` dès qu'une question a des réponses prévisibles (niveau, fréquence, volume, outils, autonomie…), le texte libre restant pour la première question et les cas ouverts, budget de questions et règle des deux questions inchangés ; entrée dans « Réglages des prompts » ; adapter scripts/smoke_real.py et le simulateur de persona de evals/run_interview_evals.py pour qu'ils répondent aux questions structurées ; avec la vraie clé : 1 essai smoke_real puis UNE exécution complète des évals d'entretien au plus (plafond 1 500 000 tokens), .tokens écrits ; verdict et part des questions posées via `ask_user` consignés. Si les seuils ne passent plus : une seule reprise ciblée, sinon documenter. Commit « evolution-03: prompt questions structurées et essai réel »
- [x] **[F4]** Documentation : README (section Utilisation : questions à choix, capture), CHANGELOG 1.1.0, PROGRESS.md racine (tableau des évolutions, écarts). Suite verte, couverture ≥ 80 %, e2e verts, `docker compose up -d --build` healthy. Commit « evolution-04: documentation 1.1.0 »
- [x] **[F5]** Finition des questions structurées. (a) Ligne d'avancement : quand un message du FDE se termine par un appel `ask_user` sans la ligne d'avancement en italique (règle D9 de specs/10-evaluations.md), le serveur l'ajoute lui-même, au même format que celui demandé par le prompt, à partir de l'état de la session ; un message déjà conforme n'est pas modifié ; la correction s'applique au texte stocké, diffusé en SSE et vu par les évals ; tests avec le faux client. (b) Slider : afficher les bornes min et max (avec l'unité) sous le curseur ; test e2e et capture mise à jour. (c) Avec la vraie clé : UNE exécution complète des évals d'entretien, les 6 personas, `--max-tokens-total 1000000`, sans délai d'attente qui la coupe (le tour dispose de 2 h), .tokens écrit, aucune reprise ; verdict D1 à D9, notes du juge et part des questions via `ask_user` consignés dans le PROGRESS.md racine (Évolutions, Réglages, Blocages si échec). Ne pas modifier specs/. Commit « evolution-05: ligne d'avancement serveur, bornes du slider, évals de confirmation »
