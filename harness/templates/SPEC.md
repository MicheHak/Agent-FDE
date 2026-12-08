# Objectif gelé — campagne « @@CAMPAIGN@@ »

> Ce fichier est IMMUABLE (son empreinte est vérifiée par `loop.sh` à chaque
> tour ; le réécrire arrête la campagne en code 2). Il définit le « fini ».
>
> ⚠ À REMPLIR AVANT DE LANCER LA BOUCLE. Un objectif flou produit des tours qui
> tournent en rond : chaque critère ci-dessous doit être vérifiable par une
> commande, pas par un jugement.

## Périmètre

<!-- Ce que la campagne couvre, en trois lignes. Cite le document de référence
     s'il y en a un (plan, audit, ticket) — et ajoute-le à PROTECTED_FILES dans
     project.sh pour qu'il soit gelé lui aussi. -->

<!-- ⚠ CAMPAGNES EN SÉRIE SUR UN MÊME PLAN (backend puis mobile puis web…) :
     GELER LE CONTRAT D'INTERFACE dans un fichier dédié (routes, payloads,
     événements — écrit par la première campagne, listé dans PROTECTED_FILES
     des suivantes), et exiger dans chaque TODO une tâche « test de conformité
     au contrat » qui lit CE fichier, pas le plan. Vécu : trois campagnes aux
     suites vertes, et 8 dérives de contrat découvertes au premier test
     d'interopérabilité — chaque côté mockait l'autre d'après la prose du
     plan, et les mocks dérivent ensemble. -->

## Critères d'acceptation (tous nécessaires pour `COMPLETE`)

1. Toutes les cases de `TODO.md` sont cochées.
2. La suite de tests passe à 100 %, avec un nombre de tests **strictement
   supérieur** au départ (mesuré au lancement : @@NTESTS@@).
3. <!-- ex. : la compilation ne produit aucun avertissement -->
4. <!-- ex. : chaque changement de comportement est documenté dans docs/… -->
5. Aucun fichier interdit touché (cf. `PROTECTED_FILES` de `project.sh`).

## Ce que « fini » ne couvre PAS (reste humain, voir `BUGS.md`)

<!-- Tout ce qui demande un œil, un micro, un navigateur, une décision produit
     ou un accès réseau : ça n'entre JAMAIS dans TODO.md, ça se pose ici et se
     déroule à la main après la campagne. -->
