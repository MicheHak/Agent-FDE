# Glossaire

Deux choses portent le mot « agent » dans ce projet. Ne pas les confondre.

| Terme | Définition |
|---|---|
| **Agent FDE** (ou « l'application ») | Le produit à construire : application web qui mène un entretien puis génère un dossier. |
| **Agent cible** | L'agent IA dont l'utilisateur a besoin. L'application ne l'exécute pas : elle génère son dossier. |
| **Dossier** | Ensemble des fichiers générés pour l'agent cible (docs, code, config). Stocké dans `output/`, livré en zip. |
| **Utilisateur** | La personne qui parle à l'Agent FDE dans le navigateur. Appelée « client » dans les prompts (point de vue du FDE). |
| **Modèle de code** | Le modèle qui implémente l'application en suivant ce pack (toi, si tu lis `AGENTS.md`). |
| **Session** (ou « projet ») | Un entretien et son dossier. Un dossier sur disque : `DATA_DIR/sessions/<id>/`. |
| **Phase** | État d'une session : `discovery`, `building`, `done`, `error`. |
| **Découverte** | Phase 1 : entretien mené par le modèle `MODEL_DISCOVERY`. Rôle « Echo ». |
| **Construction** | Phase 2 : génération du dossier par le modèle `MODEL_BUILD` avec des outils de fichiers. Rôle « Delta ». |
| **Echo / Delta** | Les deux rôles du modèle FDE de Palantir : Echo comprend le métier, Delta construit. |
| **Niveau** | Ampleur du projet de l'utilisateur : `poc`, `equipe`, `production`. Pilote la profondeur de l'entretien et du dossier. |
| **Brief** | Objet JSON qui résume l'entretien, validé par l'utilisateur. Entrée de la construction. Schéma : `schemas/brief.schema.json`. |
| **Blueprint** | Liste des fichiers obligatoires d'un dossier pour un niveau. Source : `schemas/blueprints.json`. |
| **Validateur** | Code qui vérifie un dossier (règles V1 à V13) quand le modèle appelle `finalize`. |
| **Tour** | En découverte : un message utilisateur et la réponse complète du FDE (jusqu'à 6 appels modèle). En construction : un appel modèle et l'exécution de ses outils. |
| **Outil** | Fonction que le modèle peut appeler (tool use de l'API Anthropic) : `set_level`, `start_build`, `write_file`, `read_file`, `list_files`, `delete_file`, `finalize`. |
| **Compaction** | Remplacement des gros contenus anciens de l'historique de construction par des résumés d'une ligne. |
| **Faux client** | Remplaçant du client Anthropic qui rejoue des réponses scénarisées, pour les tests et le mode démo. |
| **Persona** | Fiche d'un utilisateur simulé, jouée par un modèle pour évaluer l'entretien. |
| **Juge** | Modèle qui note une transcription ou un dossier selon une grille. |
| **SSE** | Server-Sent Events : flux HTTP utilisé pour afficher la réponse du FDE au fil de l'eau. |
| **Manifeste** | Fichier `FDE-MANIFEST.json` ajouté au zip : date, niveau, modèles, versions des prompts, tokens. |
| **As-is / To-be** | Processus actuel / processus cible avec l'agent. |
| **Humain dans la boucle** | Action de l'agent cible qui attend une validation humaine avant d'être exécutée. |
