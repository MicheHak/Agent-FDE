# 03 — Spécifications fonctionnelles

## Parcours principal

```mermaid
flowchart TD
    A["Ouvrir l'app"] --> B{"Mot de passe configuré ?"}
    B -- "Oui" --> C["Écran de connexion"]
    B -- "Non" --> D
    C --> D["Liste des projets"]
    D --> E["Nouveau projet"]
    E --> F["Message d'accueil du FDE (affiché par le front)"]
    F --> G["Entretien : questions / réponses en streaming"]
    G --> H["Le FDE fixe le niveau (badge POC / Équipe / Production)"]
    H --> G
    G --> I["Récapitulatif du brief"]
    I --> J{"L'utilisateur valide ?"}
    J -- "Corrige" --> G
    J -- "Valide" --> K["Construction : fichiers et journal en direct"]
    K --> L["Dossier prêt : résumé + téléchargement .zip"]
    L --> M{"Suite ?"}
    M -- "Modification ponctuelle" --> K
    M -- "Le besoin a changé : reprendre l'entretien" --> G
    M -- "Terminé" --> N["Fin"]
```

## Écrans

Référence visuelle et règles de comportement détaillées : `14-charte-ui.md` et `reference/frontend/mockup.html`. Le schéma ci-dessous ne donne que la disposition.

### Mise en page (desktop, > 1100 px)

```
┌──────────────────────────────────────────────────────────────────────────┐
│ FDE · Forward Deployed Engineer                     Tokens : 52k ↓ 18k ↑ │
├──────────────┬─────────────────────────────────────┬─────────────────────┤
│ + Nouveau    │  [FDE] Bonjour, je suis votre FDE…  │ ① Découverte        │
│              │                                     │ ② Construction      │
│ Projet A  ●  │  [Vous] Je veux un agent qui…       │ ③ Dossier prêt      │
│ Projet B  ✓  │                                     │                     │
│ Projet C  …  │  [FDE] Compris. Deux questions :    │ Niveau : ÉQUIPE     │
│              │   1. …                              │ « intégrations… »   │
│              │   *Découverte · équipe · 4/10*      │                     │
│              │                                     │ [Télécharger .zip]  │
│              │                                     │ Fichiers            │
│              │                                     │  docs/00-synthese…  │
│              │ ┌─────────────────────────┐ [Envoyer]│ Journal             │
│              │ │ Votre réponse…          │         │  12:01 écrit …      │
└──────────────┴─────────────────────────────────────┴─────────────────────┘
```

Mobile (≤ 1100 px) : la barre latérale et le panneau de droite deviennent des tiroirs ouverts par des boutons dans l'en-tête.

### Éléments

| Zone | Contenu | Comportement |
|---|---|---|
| En-tête | Nom, compteur de tokens de la session | Mis à jour après chaque tour et pendant la construction |
| Liste des projets | Titre, pastille d'état (● découverte, … construction, ✓ prêt, ! erreur), bouton supprimer | Clic = ouvrir ; suppression avec confirmation |
| Chat | Messages utilisateur / FDE / notes système, rendu Markdown sécurisé | Streaming token par token ; défilement automatique sauf si l'utilisateur a remonté |
| Zone de saisie | Textarea, `Entrée` = envoyer, `Maj+Entrée` = saut de ligne | Désactivée pendant le streaming et en phase `building` / `error` ; placeholder adapté à la phase |
| Stepper | Découverte → Construction → Dossier prêt | Étape courante en évidence ; état erreur en rouge |
| Niveau | Badge + justification | Apparaît dès `set_level` |
| Actions | « Télécharger le dossier (.zip) » (phase `done`) ; « Reprendre l'entretien » (phases `done` et `error`) ; « Reprendre la construction » (phase `error`) | — |
| Fichiers | Arborescence des fichiers générés avec taille | Clic = aperçu dans une fenêtre modale |
| Aperçu | Markdown rendu + diagrammes Mermaid rendus ; autres fichiers en texte brut à chasse fixe | Bouton copier le contenu |
| Journal | Événements de construction horodatés | Les plus récents en haut |

## User stories et critères d'acceptation

### US-01 — Accès protégé
En tant qu'administrateur de l'instance, je veux protéger l'accès par mot de passe pour que personne ne consomme mes crédits API.
- **CA1** Si `ACCESS_PASSWORD` est défini, toute requête `/api/*` (sauf `/api/health` et `/api/login`) sans en-tête `X-Access-Token` correct renvoie 401.
- **CA2** Le front affiche l'écran de connexion sur un 401, stocke le mot de passe dans `localStorage` après un `POST /api/login` réussi.
- **CA3** Comparaison en temps constant ; 5 échecs par minute et par IP au maximum (429 au-delà).
- **CA4** Si `ACCESS_PASSWORD` est vide, l'app fonctionne et écrit un avertissement dans les logs au démarrage.

### US-02 — Créer et reprendre des projets
- **CA1** « Nouveau projet » crée une session et l'ouvre avec le message d'accueil (non stocké, affiché par le front).
- **CA2** Recharger la page conserve tout : chat, niveau, fichiers, état.
- **CA3** La liste est triée par dernière mise à jour.

### US-03 — Entretien de découverte
- **CA1** La réponse du FDE s'affiche en streaming.
- **CA2** Le FDE pose au plus 2 questions par message (vérifié par les évals).
- **CA3** Le niveau est fixé via `set_level` et affiché en badge dès l'appel.
- **CA4** Avant `start_build`, un récapitulatif est présenté et une validation explicite est obtenue.
- **CA5** Si l'appel API échoue en cours de tour, le tour est annulé (historique restauré), un message d'erreur s'affiche et le texte de l'utilisateur est remis dans la zone de saisie.
- **CA6** Si l'utilisateur ferme l'onglet pendant une réponse, le tour se termine côté serveur ; la réponse est visible au retour.

### US-04 — Construction suivie en direct
- **CA1** Après validation, une note système « Brief validé — construction du dossier lancée » s'affiche.
- **CA2** Les fichiers apparaissent dans le panneau au fur et à mesure (rafraîchissement ≤ 3 s).
- **CA3** Fermer l'onglet n'interrompt pas la construction.
- **CA4** En fin de construction, le résumé (`finalize.resume`), la liste « À compléter par vous » et les commandes de déploiement s'affichent dans le chat.

### US-05 — Télécharger le dossier
- **CA1** Le zip contient un dossier racine nommé d'après `brief.project_name`.
- **CA2** Il contient `docs/brief-valide.json` et tous les fichiers obligatoires du blueprint du niveau.
- **CA3** Nom de fichier : `<project_name>.zip`.

### US-06 — Modifier le dossier
- **CA1** En phase `done`, un message utilisateur relance la construction avec la demande.
- **CA2** Seuls les fichiers concernés sont réécrits ; la validation finale est rejouée.
- **CA3** Le message apparaît dans le chat et le résumé de modification aussi.

### US-07 — Reprise après erreur
- **CA1** Un redémarrage du serveur pendant une construction met la session en `error` avec un message explicite.
- **CA2** « Reprendre » relance la boucle depuis le dernier état sauvegardé, sans réécrire les fichiers déjà produits.

### US-08 — Aperçu des fichiers
- **CA1** Les `.md` sont rendus en HTML assaini ; les blocs ` ```mermaid ` deviennent des diagrammes.
- **CA2** Un diagramme invalide affiche le code source et un avertissement, sans casser le reste.

### US-09 — Reprendre l'entretien
En tant qu'utilisateur, je veux rouvrir l'entretien après livraison quand le besoin a changé, pour que le brief et le dossier soient mis à jour ensemble.
- **CA1** En phase `done` ou `error`, « Reprendre l'entretien » repasse en `discovery` et affiche la note « Entretien rouvert. Dites ce qui doit changer. »
- **CA2** Le FDE repart du brief existant : il ne repose pas les questions déjà traitées, présente le récapitulatif mis à jour et redemande la validation.
- **CA3** Après validation, le dossier existant est mis à jour (pas reconstruit de zéro) et revalidé.

### US-10 — Diagnostic de configuration
- **CA1** Si la vérification des modèles a échoué au démarrage (`models_ok == false`), un bandeau l'indique en haut de page.
- **CA2** En mode démo, un bandeau « Mode démonstration : réponses simulées » est affiché.

### US-11 — Maîtrise des coûts
- **CA1** Une construction s'arrête en erreur reprenable quand elle dépasse `MAX_BUILD_TOKENS_TOTAL` ou `MAX_BUILD_TURNS`.
- **CA2** Au plus `MAX_CONCURRENT_BUILDS` constructions tournent en même temps ; les suivantes attendent, avec une ligne « En file d'attente » dans le journal.
- **CA3** Le coût estimé s'affiche à côté des tokens quand les tarifs sont configurés.

### US-12 — Conservation des données
- **CA1** Si `RETENTION_DAYS > 0`, les projets non modifiés depuis ce nombre de jours sont supprimés automatiquement (sauf ceux en construction).
- **CA2** La durée de conservation est indiquée au bas de la liste des projets (« Projets conservés 90 jours »).

## Textes de l'interface

| Clé | Texte |
|---|---|
| Accueil | « Bonjour, je suis votre **Forward Deployed Engineer**. Je vais vous poser quelques questions pour comprendre votre besoin, puis je vous livrerai un dossier complet, prêt à déployer, pour l'agent IA qu'il vous faut. **Pour commencer : quel problème voulez-vous résoudre, et pour qui ?** » |
| Placeholder découverte | « Votre réponse… » |
| Placeholder construction | « Construction en cours… » |
| Placeholder prêt | « Demander une modification du dossier… » |
| Note de lancement | « Brief validé — construction du dossier lancée. Vous pouvez fermer cette page, elle continue. » |
| Note de réouverture | « Entretien rouvert. Dites ce qui doit changer. » |
| Bandeau modèles | « Modèle introuvable ou clé API invalide : vérifiez le fichier .env. » |
| Bandeau démo | « Mode démonstration : réponses simulées. » |
| Fin | « Dossier prêt. » + résumé + « À compléter par vous » + commandes |
