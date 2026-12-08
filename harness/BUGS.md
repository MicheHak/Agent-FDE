# Défauts trouvés hors tâche & reste-à-faire humain — « agent-fde »

> Deux choses, volontairement au même endroit : c'est la file d'action de
> l'humain quand la campagne se termine.
>
> 1. **Défauts découverts hors tâche** — l'agent les CONSIGNE et ne les corrige
>    pas : une correction non demandée n'est ni testée ni relue.
> 2. **Reste-à-faire humain** — tout ce qui ne passe pas la grille d'une tâche
>    automatisable : vérification à l'œil, recette manuelle, décision produit,
>    appel réseau, publication. À poser D'AVANCE, avant de lancer la boucle.
>
<!-- # lint-ignore-begin : la règle 4 DOIT nommer le dépôt du moteur — c'est son adresse de remontée, pas une dépendance au projet hôte. -->
> La boucle ajoute elle-même une ligne ici quand elle commite un **sauvetage**
> (travail d'un tour coupé, tests verts mais tâche non relue).
>
> ⚠ **Un défaut DU MOTEUR ne se range pas ici — ou pas seulement.** Ce fichier
> est la file de CE projet. Si ce qui cloche vient du harness lui-même (la
> boucle, le préflight, le banc, `init.sh`, une commande, un message trompeur),
> c'est la **règle 4** qui s'applique : ouvrir une **issue GitHub sur
> MicheHak/harness-loop**, tout de suite. Ce dépôt est public : l'issue décrit le
> défaut du moteur, jamais ce projet (ni nom, ni code, ni donnée). Le corriger ici serait perdu au prochain
> portage (règle 3), et le taire condamne le projet suivant à le redécouvrir.
> Dire ce qui était attendu, ce qui s'est produit, et comment le reproduire.
<!-- # lint-ignore-end -->

## Reste-à-faire humain

- [ ] Fournir `ANTHROPIC_API_KEY` et fixer un budget pour les étapes 10 à 12 (plafonds du plan : 300 k, 1,5 M par exécution x3, 6 M par exécution), puis activer `PAID_API_TASKS`, `PAID_API_SCRIPTS` et `PAID_API_MAX_TOKENS` dans `harness/project.sh` et rejouer E10 à E12.
- [ ] Recette visuelle du front (navigateur) face à `specs/reference/frontend/mockup.html`.
- [ ] Déploiement sur le VPS (domaine, Caddy), puis tag `v1.0.0`.
- [ ] `git push` de la branche `campagne/fde-build` et ouverture de la PR (le harness refuse les publications).

## Défauts découverts hors tâche

<!-- Format : - [ ] **titre** (fichier:ligne) — ce qui cloche, ce qu'on attendait -->
