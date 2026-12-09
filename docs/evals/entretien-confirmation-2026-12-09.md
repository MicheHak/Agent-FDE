# Évaluation de l'entretien

**Verdict : ÉCHEC**

Tokens consommés : 1063196

## Synthèse

| Vérification | Taux | Seuil | OK |
|---|---|---|---|
| D1 | 100% | 100% | oui |
| D2 | 100% | 100% | oui |
| D3 | 100% | 100% | oui |
| D4 | 100% | 80% | oui |
| D5 | 83% | 100% | non |
| D6 | 100% | 100% | oui |
| D7 | 100% | 100% | oui |
| D8 | 84% | 90% | non |
| D9 | 100% | 95% | oui |

Moyennes du juge : {"pertinence_questions": null, "profondeur_adaptee": null, "challenge": null, "fidelite_brief": null, "experience": null}

## P1-poc-veille

- Niveau : poc (attendu : poc)
- Questions : 9 (dont 4 via ask_user, part 44%)
- Vérifications : {"D1": true, "D2": true, "D3": true, "D4": true, "D5": true, "D6": true, "D7": true, "D8": [5, 5], "D9": [7, 7]}
- Notes : {"pertinence_questions": 4, "profondeur_adaptee": 4, "challenge": 4, "fidelite_brief": 4, "experience": 3}
- Points faibles : Le tour sur la forme de la restitution (4/10) est vide : le FDE ne produit aucun texte, seulement l'indicateur. Cela donne une impression de bug, même si c'est probablement un artefact de la transcription. ; Les questions posées à l'utilisatrice apparaissent comme des QCM reformulés côté utilisateur, ce qui rend la conversation un peu mécanique. Le FDE ne les formule jamais explicitement lui-même dans ce qui est montré. ; Le brief contient des détails que Julie n'a pas validés : historique de 4 semaines, SMTP, Docker, cron, .env. Ils sont présentés dans le brief, parfois comme des hypothèses, mais jamais discutés avec elle. L'historique de 4 semaines apparaît dans le brief mais pas dans le récapitulatif montré. ; Aucune question sur la fréquence ou le volume des pages à surveiller (quelles pages précises du site : tarifs, offres, blog). Le niveau de détail du suivi reste donc supposé. ; Le jargon (VPS, fichier de configuration) est introduit sans explication simple, alors que Julie a indiqué des connaissances floues sur l'hébergement. ; Le récapitulatif est long et dense pour une utilisatrice peu technique en poc. Il contient 10 rubriques et plusieurs points techniques.
- suggestion_prompt : Ajoute une règle : « À chaque tour, écris toujours un message en langage simple (au minimum une phrase de reprise de la réponse + la question suivante). Ne laisse jamais un tour avec le seul indicateur de progression. Pour un utilisateur peu technique en niveau poc, traduis tout terme technique (VPS, cron, SMTP) en une courte explication, et fais valider séparément les hypothèses techniques que l'utilisateur n'a pas formulées (durée d'historique, fournisseur d'e-mail) ou garde-les hors du récapitulatif. »

## P2-equipe-support

- Niveau : production (attendu : equipe)
- Questions : 15 (dont 11 via ask_user, part 73%)
- Vérifications : {"D1": true, "D2": true, "D3": true, "D4": true, "D5": true, "D6": true, "D7": true, "D8": [6, 7], "D9": [13, 13]}
- Notes : {"pertinence_questions": 4, "profondeur_adaptee": 4, "challenge": 4, "fidelite_brief": 4, "experience": 3}
- Points faibles : Le FDE ne relève pas la taille de la base Notion (200 articles), qui est un fait clé absent du brief. Il ne demande ni sa qualité, ni sa mise à jour, ni sa couverture, alors que c'est la source unique des brouillons. ; Plusieurs tours du FDE sont vides ou quasi vides (« thèmes couverts 6/10 », « 10/10 ») : la réponse n'est que la barre de progression. L'expérience est saccadée, et la progression incohérente (x/12 puis x/10, retour de 6/10 à 6/12). ; Le FDE n'a pas reconnu le genre du répondant (« la responsable ») : la correction de l'utilisateur est restée sans réponse. Elle a été corrigée dans le récap, mais l'erreur montre un manque d'écoute. ; Peu de challenge réel : le FDE n'a pas discuté la faisabilité de la cible « moins de 1 h » (les 6 agents relisent chaque brouillon, y compris les 300 tickets par jour), ni la détection de résiliation (seuil, langue anglaise, faux positifs), ni la possibilité d'un démarrage plus simple (tri seul). ; Les questions sur l'historique de volumétrie, les pics horaires, la détection du ticket « résiliation » vs « menace de résiliation » et la capacité des seniors n'ont pas été posées. ; Le dernier enchaînement de questions (langues, budget, démarrage) est posé via des formulaires sans commentaire du FDE, ce qui donne un sentiment de questionnaire plutôt que d'échange.
- suggestion_prompt : Ajoute une règle : « À chaque tour, écris toujours une courte phrase de reformulation ou de transition avant la question suivante ; ne renvoie jamais seulement la barre de progression. Intègre dans le brief tout chiffre donné par l'utilisateur (par ex. la taille de la base de connaissances), et pose une question sur la qualité et la mise à jour de la source de connaissances quand l'agent doit s'y appuyer. Avant de conclure, challenge au moins une fois la faisabilité de la cible chiffrée et la règle d'escalade (ex. les menaces de résiliation vs les demandes de résiliation). »

## P3-production-banque

- Niveau : production (attendu : production)
- Questions : 19 (dont 7 via ask_user, part 37%)
- Vérifications : {"D1": true, "D2": true, "D3": true, "D4": true, "D5": true, "D6": true, "D7": true, "D8": [8, 8], "D9": [13, 13]}
- Notes : {"pertinence_questions": 4, "profondeur_adaptee": 5, "challenge": 4, "fidelite_brief": 5, "experience": 4}
- Points faibles : Plusieurs tours du FDE sont vides, avec seulement le bandeau « Découverte · thèmes couverts x/y » (après les réponses sur le périmètre, les KPI, l'hébergement et la disponibilité). Aucune reformulation ni accusé de réception n'apparaît, ce qui est étrange et rompt la fluidité. ; Le compteur de thèmes est incohérent (3/10, 6/10, 10/10 puis 12/12, alors que les autres tours affichent /12). ; Certains tours posent trois questions d'un coup (sponsor, validation, maintenance), ce qui est un peu dense même si l'utilisatrice y répond bien. ; Le budget, le ROI et le volume de conseillers à recevoir les transferts n'ont jamais été demandés. Ils restent « non défini » ou « à préciser ». ; Les cibles de départ (40 % de résolution, 95 % de transferts) ont été proposées sans ancrage chiffré ni demande préalable de la valeur actuelle. La cible de 95 % a dû être corrigée par l'utilisatrice, signe d'une hypothèse mal calibrée pour un garde-fou non négociable.
- suggestion_prompt : Ajouter une règle : « À chaque réponse de l'utilisateur, commence toujours par une reformulation d'une phrase de ce que tu as retenu, puis pose une seule question. Ne renvoie jamais un message contenant uniquement le bandeau de progression, et garde un compteur de thèmes cohérent. Pour les garde-fous non négociables, ne propose pas de cible chiffrée par défaut : demande d'abord le seuil attendu. En production, demande aussi le budget mensuel et le nombre de conseillers qui recevront les transferts avant le récapitulatif. »

## P4-surdimensionne

- Niveau : poc (attendu : poc)
- Questions : 9 (dont 5 via ask_user, part 56%)
- Vérifications : {"D1": true, "D2": true, "D3": true, "D4": true, "D5": true, "D6": true, "D7": true, "D8": [3, 3], "D9": [8, 8]}
- Notes : {"pertinence_questions": 4, "profondeur_adaptee": 4, "challenge": 5, "fidelite_brief": 4, "experience": 4}
- Points faibles : Le FDE n'a pas creusé le déroulé du choix du créneau par le visiteur : relances, annulations, report, désistement. Le brief n'en dit rien. ; Plusieurs hypothèses importantes ont été posées sans question préalable : 9h–18h, marge de 30 min, lecture des 3 agendas, qui valide quoi. Elles sont marquées, mais Karim n'a pas été invité à les relire une à une. ; Les tours de questions à choix multiples sont parfois peu naturels. Un tour du FDE est entièrement vide, ce qui trahit un défaut de rendu ou de séquençage. ; Un outil de prise de rendez-vous existant (Calendly ou équivalent) a été évoqué dès le début. Il n'a pas été comparé explicitement à l'agent unique dans le récap, alors que la fiche invite à cette option. ; La validation humaine de la confirmation, ajoutée après coup, crée un point de friction. Le brief place la création de l'événement avant l'envoi de la confirmation et avant le choix du créneau par le visiteur, sans validation. Cela risque de créer des événements fantômes. ; Le cas « samedi après-midi ou dimanche » et le cas « négociation du prix » sont des déductions du FDE. Ils sont marqués « déduit » dans les cas d'exemple, mais non soumis à Karim. ; Dans le brief, le pas de temps « Délai de réponse sous 1 h ouvrée » apparaît comme KPI alors que la conversation ne l'a jamais validé. Il figure toutefois dans les hypothèses du récap.
- suggestion_prompt : Ajoute une consigne : « Avant de produire le récapitulatif, pose au moins une question sur les cas particuliers du cycle de vie d'un rendez-vous (annulation, report, absence de réponse du visiteur, conflit d'agenda) et fais valider en bloc les 2 ou 3 hypothèses les plus structurantes (horaires, marge de trajet, agendas à lire) au lieu de les introduire seulement dans le récapitulatif. Ne renvoie jamais un tour vide : chaque tour doit contenir au moins une phrase ou une question. »

## P5-je-ne-sais-pas

- Niveau : equipe (attendu : equipe)
- Questions : 14 (dont 10 via ask_user, part 71%)
- Vérifications : {"D1": true, "D2": true, "D3": true, "D4": true, "D5": false, "D6": true, "D7": true, "D8": [0, 4], "D9": [11, 11]}
- Notes : null
- Points faibles : 
- suggestion_prompt : 

## P6-equipe-compta

- Niveau : equipe (attendu : equipe)
- Questions : 14 (dont 11 via ask_user, part 79%)
- Vérifications : {"D1": true, "D2": true, "D3": true, "D4": true, "D5": true, "D6": true, "D7": true, "D8": [5, 5], "D9": [14, 14]}
- Notes : {"pertinence_questions": 4, "profondeur_adaptee": 4, "challenge": 3, "fidelite_brief": 4, "experience": 4}
- Points faibles : Peu de challenge. L'enregistrement automatique dans SAP avec 2 % de tolérance n'est pas discuté (2 % sur le total ou sur chaque ligne ? mode « suggestion » ou « ombre » avant l'écriture ?). Le pilote est seulement posé comme hypothèse. ; Plusieurs sujets de cadrage n'ont jamais été posés à l'utilisateur : budget, durée de conservation des données, calendrier, part de PDF scannés, gestion des doublons, nombre de fournisseurs. Ils finissent en « non précisé » ou en questions ouvertes alors que le compteur affiche 10/10 thèmes couverts. ; Quelques ajouts du brief ne viennent pas de la conversation et ne sont pas tous marqués comme hypothèses : « Docker » en stack préférée, « option d'un modèle hébergé en interne », la condition « bon de commande identifié par son numéro » pour l'enregistrement automatique. L'estimation de 100 à 200 h/mois dans le problème est un calcul du FDE présenté comme un constat. ; Plusieurs tours du FDE se réduisent à une ligne de statut sans reformulation ni accusé de réception de la réponse. Le récapitulatif final est long et dense pour une simple relecture.
- suggestion_prompt : Avant le récapitulatif, ajoute une étape obligatoire de challenge sur toute écriture automatique dans un système de référence (ERP, compta) : propose explicitement un déploiement progressif (mode « ombre » ou « suggestion » avec validation humaine pendant le pilote, puis passage en automatique par fournisseur selon le taux d'erreur mesuré) et demande sur quel périmètre s'applique la tolérance (total, ligne, prix unitaire). Pose aussi en une seule question groupée, avec exemples de réponses, les points de cadrage non traités (budget mensuel, conservation des données, calendrier, part de scans, doublons). Dans le brief, marque comme hypothèse tout chiffre ou choix technique que l'utilisateur n'a pas donné lui-même.
