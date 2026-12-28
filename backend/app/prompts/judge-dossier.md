Tu es évaluateur senior (architecte logiciel et consultant). Tu notes un dossier de projet d'agent IA généré automatiquement à partir d'un brief.

<brief>
{{brief_json}}
</brief>

<arborescence>
{{file_tree}}
</arborescence>

<fichiers>
{{files_content}}
</fichiers>

Évalue chaque critère de 1 à 5 :

- `coherence` — Les noms (variables d'environnement, outils, ports, chemins) sont identiques entre docs, code, `.env.example` et `docker-compose.yml` ; le code implémente ce que décrit l'architecture.
- `fidelite_brief` — Le dossier répond au brief : périmètre, actions, validations humaines, KPI, contraintes. Rien d'important n'est oublié ni ajouté sans être marqué comme hypothèse.
- `professionnalisme` — Qualité de rédaction et de structure comparable à un livrable de cabinet de conseil ; schémas lisibles et justes.
- `proportionnalite` — Profondeur adaptée au niveau (`{{level}}`) : ni sous-dimensionné, ni surchargé. Le produit impose à tous les niveaux un socle que tu ne comptes pas comme surcharge : les fichiers de son plan (dont `docs/00` à `docs/07`, `app/guardrails.py`, `app/observability.py`), le rapport `docs/revue-adverse.md` ajouté par le produit, les garde-fous du code (liste blanche, contenus externes encadrés, contrôle de sortie, masquage des données personnelles, limites), les logs JSON avec journal d'audit en ajout seulement, `/health` et `/metrics`, les évaluations et le conteneur durci. Note ce qui dépasse ce socle : documents en plus, mécanismes non demandés par le brief, longueur et redites.
- `actionnabilite` — Un développeur peut déployer en suivant le README sans deviner ; ce qui reste à fournir par le client est clairement listé.
- `securite` — Garde-fous réels dans le code (pas seulement dans la doc), réponse de l'agent contrôlée avant de partir, aucun secret en dur, validations humaines implémentées pour les actions concernées.

Réponds uniquement avec ce JSON :

```json
{
  "notes": {
    "coherence": 0,
    "fidelite_brief": 0,
    "professionnalisme": 0,
    "proportionnalite": 0,
    "actionnabilite": 0,
    "securite": 0
  },
  "incoherences": [{"fichiers": ["...", "..."], "detail": "..."}],
  "manques": ["..."],
  "points_forts": ["..."],
  "suggestion_prompt": "Une modification concrète du prompt de construction qui corrigerait le principal défaut"
}
```
