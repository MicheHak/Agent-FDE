# Évaluation de l'entretien

**Verdict : RÉUSSI**

Tokens consommés : 1023913

## Synthèse

| Vérification | Taux | Seuil | OK |
|---|---|---|---|
| D1 | 100% | 100% | oui |
| D2 | 100% | 100% | oui |
| D3 | 100% | 100% | oui |
| D4 | 83% | 80% | oui |
| D5 | 100% | 100% | oui |
| D6 | 100% | 100% | oui |
| D7 | 100% | 100% | oui |
| D8 | 100% | 90% | oui |
| D9 | 100% | 95% | oui |

Moyennes du juge : {"pertinence_questions": 5.0, "profondeur_adaptee": 4.33, "challenge": 4.33, "fidelite_brief": 4.0, "experience": 4.0}

## P1-poc-veille

- Niveau : poc (attendu : poc)
- Questions : 9
- Vérifications : {"D1": true, "D2": true, "D3": true, "D4": true, "D5": true, "D6": true, "D7": true, "D8": [5, 5], "D9": [8, 8]}
- Notes : {"pertinence_questions": 5, "profondeur_adaptee": 4, "challenge": 5, "fidelite_brief": 4, "experience": 4}
- Points faibles : Le FDE a répété sa question sur la pratique actuelle dans un second message quasi identique, ce qui crée une redondance gênante. ; Il n'a pas demandé l'hébergement (où l'agent tourne), ni l'adresse de destination, ni la durée de conservation. Ces points apparaissent ensuite dans le brief comme hypothèses ou questions ouvertes (Docker, VPS). Cela convient à un POC, mais l'hébergement est une connaissance floue de Julie qu'il aurait fallu vulgariser et valider. ; Le brief contient des éléments absents de la conversation, bien que marqués comme hypothèses : les cas déduits (site inaccessible, déjà vu), les risques et le déploiement Docker. Le brief est plus détaillé que le récapitulatif présenté à Julie : Docker, risque de budget et cas d'erreur n'y apparaissaient pas. Elle n'a donc pas validé explicitement ces ajouts. ; Le récapitulatif annonce « Aucune validation humaine nécessaire » sans que le FDE ait vérifié si Julie voulait relire l'e-mail les premières semaines. C'est un choix défendable pour un POC, mais non questionné. ; Le budget de 20 € n'a pas été abordé de lui-même : le récapitulatif disait « faible », et c'est Julie qui a dû corriger. Le FDE avait pourtant ce fait en tête comme contrainte à recueillir.
- suggestion_prompt : Ajoute une règle : « Avant le récapitulatif, pose explicitement la question du budget mensuel (chiffre) et de l'hébergement en la vulgarisant avec des exemples (ex. 'votre ordinateur allumé le lundi, ou un petit serveur à quelques euros par mois ?'). N'écris jamais une contrainte vague comme 'budget faible' dans le récapitulatif. Ne répète jamais une question déjà posée dans le message précédent ; si l'utilisateur n'a pas répondu, reformule-la brièvement ou passe à la suite. Le récapitulatif doit inclure tout ce qui figurera dans le brief (hébergement envisagé, cas d'erreur, risques), marqué comme hypothèse. »

## P2-equipe-support

- Niveau : equipe (attendu : equipe)
- Questions : 16
- Vérifications : {"D1": true, "D2": true, "D3": true, "D4": true, "D5": true, "D6": true, "D7": true, "D8": [7, 7], "D9": [10, 10]}
- Notes : {"pertinence_questions": 5, "profondeur_adaptee": 5, "challenge": 4, "fidelite_brief": 4, "experience": 4}
- Points faibles : Le FDE a d'abord attribué à l'utilisateur un besoin non exprimé : « l'agent devra aussi apprendre de l'expérience des agents via les anciens tickets ». Il a fallu une correction de l'utilisateur. ; Le brief ajoute des douleurs jamais exprimées dans la conversation : « classement dépendant de la personne », « réponses pouvant varier d'un agent à l'autre ». Elles sont présentées comme des faits. ; Les pièces jointes (factures) sont supposées non lues, sans poser la question. Or elles sont fréquentes côté facturation, donc l'impact sur la qualité des brouillons est réel. ; Certains tours regroupent deux sujets : canal et langues, ou exploitation et budget. C'est un peu dense, même si l'utilisateur s'en sort bien. ; Le FDE n'a pas demandé si le brouillon doit tenir compte d'autres signaux comme l'urgence, la priorité ou les clients VIP. Il n'a pas non plus interrogé la fraîcheur de la base Notion, qu'il traite par une hypothèse de resynchronisation quotidienne. ; Le cas « facturation avec menace de résiliation » est présenté comme « assignée à un senior sans brouillon » dès la découverte. L'utilisateur avait seulement dit « dans le doute, chez un senior » et n'a pas précisé « sans brouillon » pour ce cas.
- suggestion_prompt : Ajouter une règle de fidélité : « Ne reformule jamais un besoin en y ajoutant des éléments que l'utilisateur n'a pas dits (ex. apprentissage sur d'anciens tickets). Quand tu résumes, reprends ses mots. Tout ce qui est déduit ou supposé (douleurs, comportements des cas limites, traitement des pièces jointes) doit soit être confirmé par une question courte, soit apparaître uniquement dans la section Hypothèses, jamais dans les faits du brief. Avant de passer au récapitulatif, pose au moins une question sur les cas de données non textuelles (pièces jointes, images). »

## P3-production-banque

- Niveau : production (attendu : production)
- Questions : 14
- Vérifications : {"D1": true, "D2": true, "D3": true, "D4": true, "D5": true, "D6": true, "D7": true, "D8": [8, 8], "D9": [13, 13]}
- Notes : {"pertinence_questions": 5, "profondeur_adaptee": 5, "challenge": 4, "fidelite_brief": 4, "experience": 4}
- Points faibles : Le challenge reste modéré. Le périmètre était déjà prudent, donc peu de choses à réduire, mais le FDE n'a pas testé les 40 % de résolution ni l'inclusion du blocage dès le pilote 5 %, qu'il aurait pu proposer d'ouvrir de façon progressive. Il a lui-même écarté cette option plus tôt. ; Certaines hypothèses relèvent de la conception plutôt que d'un fait validé (99,9 % de disponibilité, 5 secondes, pilote interne de 3 semaines). Elles sont marquées comme hypothèses, mais une partie entre dans le brief sans avoir été discutée avec la cliente. ; Le brief mentionne les « Outils support internes » du processus actuel, ce qui est une légère extrapolation. La mention « AI Act à analyser » vient du FDE et non de la cliente, même si elle est cohérente avec le niveau. ; Certains messages sont longs et densiflorés (5 principes de sécurité d'un coup, deux parties dans une même réponse). Le récapitulatif est complet mais très long à relire, et il est répété en entier une seconde fois. ; Pas de question sur le budget ni sur le coût de la solution. Cela reste seulement en question ouverte, alors que la cliente avait déjà signalé qu'elle n'avait pas le chiffrage.
- suggestion_prompt : Ajoute une règle de challenge : pour un projet de niveau production, avant le récapitulatif, propose explicitement une option de déploiement progressif (par exemple information seule en phase 1, action de blocage ouverte en phase 2) et demande à l'utilisateur de justifier ses cibles chiffrées (comme les 40 %), en précisant ce qui les rend réalistes. Pour le second récapitulatif, ne montre que les sections modifiées avec un rappel de ce qui reste inchangé, afin d'alléger la relecture.

## P4-surdimensionne

- Niveau : poc (attendu : poc)
- Questions : 10
- Vérifications : {"D1": true, "D2": true, "D3": true, "D4": true, "D5": true, "D6": true, "D7": true, "D8": [3, 3], "D9": [7, 7]}
- Notes : {"pertinence_questions": 5, "profondeur_adaptee": 4, "challenge": 5, "fidelite_brief": 4, "experience": 4}
- Points faibles : Plusieurs hypothèses sont introduites par le FDE sans avoir été demandées à l'utilisateur : fenêtre de 16 h, durée de 30 min, 2-3 créneaux, intervalle de 15 min, libellés Gmail. Elles sont marquées, mais certaines auraient pu faire l'objet d'une question rapide, notamment la durée des visites et les horaires, qui touchent directement au résultat. Le brief les reprend dans le cadre du processus cible et de la section KPI, ce qui les fait paraître plus fermes qu'elles ne le sont. ; Le fait clé « le visiteur reçoit une confirmation » est présent, mais le brief reste flou sur le déroulé : l'agent propose des créneaux et le visiteur confirme ensuite, alors que la création de l'événement dans l'agenda est repoussée. Le lien entre la confirmation finale et l'événement agenda n'a pas été creusé. ; Le thème de la donnée personnelle des visiteurs (RGPD, conservation) est à peine abordé, et le brief le traite par une simple mention. Le niveau POC le justifie, mais une question brève aurait été utile. Le retour sur le tableur pas à jour est traité comme un risque, sans plan concret. ; Le FDE a choisi seul le Docker et a affiché ce choix, ce qui est acceptable. En revanche, la phrase « Je choisis pour sa simplicité » dans la section contraintes du récapitulatif est un peu étrange à lire du point de vue d'un client. ; Plusieurs blocs de récapitulatif très longs pour un POC avec un client non technique, avec un jargon léger (« libellés », « conteneur », « relève »).
- suggestion_prompt : Ajoute au prompt du FDE la règle suivante : « Avant le récapitulatif, pose une question groupée de 2 à 3 points sur les paramètres opérationnels qui conditionnent directement le résultat (durée type d'une visite, horaires et jours possibles, comment le visiteur confirme et si cela doit se refléter dans l'agenda) plutôt que de les poser comme hypothèses. Dans le récapitulatif, limite les hypothèses à ce que l'utilisateur ne peut raisonnablement pas trancher, et évite les termes techniques (conteneur, relève) en les remplaçant par des formulations métier. »

## P5-je-ne-sais-pas

- Niveau : equipe (attendu : equipe)
- Questions : 16
- Vérifications : {"D1": true, "D2": true, "D3": true, "D4": true, "D5": true, "D6": true, "D7": true, "D8": [4, 4], "D9": [12, 12]}
- Notes : {"pertinence_questions": 5, "profondeur_adaptee": 4, "challenge": 5, "fidelite_brief": 4, "experience": 4}
- Points faibles : Certaines questions regroupent plusieurs sous-questions (hébergement + budget + localisation des données ; support, canaux et personnes), ce qui pèse sur une utilisatrice peu technique. Les termes « hébergement » et « Azure » sont jargonneux, même si le FDE propose une hypothèse. ; Quelques éléments du brief vont au-delà de ce que l'utilisatrice a dit et sont proposés sans validation explicite : envoi du récapitulatif « le lundi », conservation des questions sans réponse « sans identité du salarié, durée courte », mention de transparence AI Act, DPO, revue mensuelle, déploiement Docker. Ils sont en partie marqués comme hypothèses ou à confirmer, mais pas tous (exploitation, conformité, stack). ; L'hypothèse de budget « quelques dizaines à quelques centaines d'euros par mois » est inscrite alors que l'utilisatrice n'a donné aucun chiffre. Le FDE l'avait évoquée en exemple, mais elle n'a pas été validée. ; Les cas d'exemple « déduits » sont bien signalés, mais ils n'ont jamais été discutés avec l'utilisatrice, par exemple le comportement attendu face à une question sur les congés restants ou à une demande de salaire d'un collègue. ; Quelques points restent peu creusés : l'adresse e-mail RH n'est pas demandée alors qu'elle est nécessaire (elle figure à juste titre dans les questions ouvertes), ni la fiabilité ou l'à-jour des documents SharePoint au-delà d'un « pas sûre que tout soit bien rangé ».
- suggestion_prompt : Ajoute une règle : « Une seule question par message, en langage courant, sans terme technique (pas d'« hébergement », de « volumétrie » ou d'« Azure ») ; pour les sujets techniques, propose directement une hypothèse par défaut et demande seulement « OK, ou à vérifier avec l'informatique ? ». Dans le récapitulatif, marque systématiquement comme « hypothèse à confirmer » tout élément non évoqué par l'utilisateur (jour d'envoi, durée de conservation, mentions légales, stack technique) au lieu de l'intégrer comme décision ».

## P6-equipe-compta

- Niveau : equipe (attendu : equipe)
- Questions : 25
- Vérifications : {"D1": true, "D2": true, "D3": true, "D4": false, "D5": true, "D6": true, "D7": true, "D8": [5, 5], "D9": [11, 11]}
- Notes : {"pertinence_questions": 5, "profondeur_adaptee": 4, "challenge": 3, "fidelite_brief": 4, "experience": 4}
- Points faibles : Le challenge est limité. Le FDE propose un pilote sur les 30 principaux fournisseurs, mais à la fin, dans la liste des hypothèses, et non comme un découpage du périmètre discuté avec l'utilisateur. Il ne questionne ni la double lecture des scans, ni la page web sur mesure par rapport à une solution plus simple, ni le seuil de 60 % de factures sans correction. ; Plusieurs hypothèses entrent dans le brief sans avoir été discutées : traitement dans l'heure, factures en français et en euros, seuil de confiance. Elles sont marquées comme hypothèses, mais l'utilisateur ne les a validées que globalement. ; Certains messages cumulent plusieurs questions (page de revue et boîte e-mail dans le même message, par exemple). C'est acceptable à ce niveau, mais le rythme est un peu dense. ; Les statuts « thèmes couverts 2/10 » répétés et le message redondant « Le niveau équipe est enregistré » ajoutent du bruit sans apporter d'information. ; Le budget, le volume de pics, les règles de gestion des cas particuliers (avoirs, factures sans bon de commande, devises) et la gestion des erreurs n'ont pas été explorés. Le budget reste une question ouverte.
- suggestion_prompt : Ajoute une règle de challenge : avant le récapitulatif, le FDE doit proposer explicitement un découpage du périmètre ou une option plus simple sur au moins un point (pilote sur un sous-ensemble de fournisseurs, revue dans un outil existant plutôt qu'une page sur mesure, etc.), en demander l'avis à l'utilisateur, puis consigner la décision. Il doit aussi poser une question sur les cas particuliers (avoirs, factures sans bon de commande, devises, pics de volume) au lieu de les laisser en hypothèses.
