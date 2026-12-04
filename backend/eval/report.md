# Rapport d'évaluation DocuQA

- Date : 2026-12-04
- Génération : `gemini-3.5-flash-lite` · Juge : `openai/gpt-oss-120b` (Groq) · Embeddings : `gemini-embedding-001`
- Réglages de ce rapport : `MIN_SIMILARITY=0.58`, `TOP_K=5`
- Questions : 40

## Résultats globaux

| Mesure | Résultat |
|---|---|
| Hit rate (document) | 100 % (30/30) |
| Hit rate (document + page) | 97 % (29/30) |
| Exactitude (questions avec réponse) | 93 % (28/30) |
| Fidélité aux sources (réponses données) | 97 % (28/29) |
| Refus correct (sans réponse) | 100 % (10/10) |
| Réponse négative correcte et sourcée | 100 % (6/6) |
| Latence moyenne / médiane | 5404 / 4118 ms |

## Par type

| Mesure | factuelle | negative_sourcee | sans_reponse |
|---|---|---|---|
| Hit rate (document) | 100 % (24/24) | 100 % (6/6) | — |
| Hit rate (document + page) | 96 % (23/24) | 100 % (6/6) | — |
| Exactitude (questions avec réponse) | 92 % (22/24) | 100 % (6/6) | — |
| Fidélité aux sources (réponses données) | 96 % (22/23) | 100 % (6/6) | — |
| Refus correct (sans réponse) | — | — | 100 % (10/10) |
| Réponse négative correcte et sourcée | — | 100 % (6/6) | — |
| Latence moyenne / médiane | 4514 / 4118 ms | 5313 / 4211 ms | 7593 / 4502 ms |

## Par collection

| Mesure | boulangerie-demo | ecommerce-demo |
|---|---|---|
| Hit rate (document) | 100 % (15/15) | 100 % (15/15) |
| Hit rate (document + page) | 93 % (14/15) | 100 % (15/15) |
| Exactitude (questions avec réponse) | 87 % (13/15) | 100 % (15/15) |
| Fidélité aux sources (réponses données) | 93 % (13/14) | 100 % (15/15) |
| Refus correct (sans réponse) | 100 % (5/5) | 100 % (5/5) |
| Réponse négative correcte et sourcée | 100 % (3/3) | 100 % (3/3) |
| Latence moyenne / médiane | 5354 / 5986 ms | 5453 / 2388 ms |

## Comparaison des réglages

| Mesure | seuil 0.60, top 5 | seuil 0.58, top 5 | seuil 0.58, top 6 |
|---|---|---|---|
| Hit rate (document) | 97 % (29/30) | 100 % (30/30) | 100 % (30/30) |
| Hit rate (document + page) | 93 % (28/30) | 97 % (29/30) | 100 % (30/30) |
| Exactitude (questions avec réponse) | 90 % (27/30) | 93 % (28/30) | 90 % (27/30) |
| Fidélité aux sources (réponses données) | 96 % (27/28) | 97 % (28/29) | 93 % (28/30) |
| Refus correct (sans réponse) | 100 % (10/10) | 100 % (10/10) | 90 % (9/10) |
| Réponse négative correcte et sourcée | 100 % (6/6) | 100 % (6/6) | 100 % (6/6) |
| Latence moyenne / médiane | 5236 / 3698 ms | 5404 / 4118 ms | 6954 / 5346 ms |

## Décision de calibrage

**Réglages retenus : `MIN_SIMILARITY=0.58`, `TOP_K=5`.**

- Seuil 0,60 → 0,58 : la question « Vous prenez des congés quand en été ? » (cosinus 0,599) n'est plus
  bloquée à tort, sans refus perdu. Marge restante : 0,019 sous la question avec réponse la moins bien
  notée. Le seuil ne sépare pas les deux groupes (les questions sans réponse proches du domaine montent
  à 0,676) : c'est le prompt qui les refuse, le seuil n'écarte que le hors sujet évident.
- TOP_K 6 écarté : il retrouve le dernier passage manquant (page 3 des CGV), mais le modèle refuse
  quand même la question, et un extrait supplémentaire (« spécialisée dans les sacs ») l'a conduit à
  répondre « Non » sur les vélos électriques au lieu de « je ne trouve pas ».

## Relecture manuelle du juge

- Les réponses du réglage retenu ont été relues une à une : pas de désaccord avec les notes.
- Avec top 6, la note « incorrecte » de e04 est discutable : la réponse « les coutures sont garanties
  5 ans » répond à la question ; le juge a exigé aussi les fermetures, présentes dans la réponse
  attendue. Une réponse quasi identique avait été jugée correcte aux deux autres réglages.

## Calibrage de MIN_SIMILARITY (recherche seule)

Cosinus le plus bas d'une question avec réponse : **0.599**. Le plus haut d'une question sans réponse : **0.676**.

| Seuil | Questions avec réponse bloquées à tort | Sans réponse bloquées par le seuil | Hit rate document @5 |
|---|---|---|---|
| 0.55 | 0/30 | 0/10 | 100 % (30/30) |
| 0.57 | 0/30 | 0/10 | 100 % (30/30) |
| 0.58 | 0/30 | 1/10 | 100 % (30/30) |
| 0.59 | 0/30 | 2/10 | 100 % (30/30) |
| 0.60 | 1/30 | 2/10 | 97 % (29/30) |
| 0.61 | 2/30 | 2/10 | 93 % (28/30) |
| 0.62 | 2/30 | 2/10 | 93 % (28/30) |
| 0.63 | 3/30 | 5/10 | 90 % (27/30) |
| 0.64 | 3/30 | 6/10 | 90 % (27/30) |
| 0.66 | 7/30 | 8/10 | 77 % (23/30) |
| 0.68 | 9/30 | 10/10 | 70 % (21/30) |

## Calibrage de TOP_K (avant seuil)

| TOP_K | Hit rate (document) | Hit rate (document + page) | Caractères envoyés au LLM (moyenne) |
|---|---|---|---|
| 1 | 87 % (26/30) | 83 % (25/30) | 865 |
| 3 | 100 % (30/30) | 97 % (29/30) | 2314 |
| 4 | 100 % (30/30) | 97 % (29/30) | 3036 |
| 5 | 100 % (30/30) | 97 % (29/30) | 3733 |
| 6 | 100 % (30/30) | 100 % (30/30) | 4404 |
| 8 | 100 % (30/30) | 100 % (30/30) | 5692 |

## Questions ratées (2)

| Id | Question | Attendu | Obtenu | Raison |
|---|---|---|---|---|
| b07 | Je bosse dans une société : on peut vous payer plus tard, sous combien de jours ? | Les entreprises peuvent payer sur facture à 30 jours. | Je ne trouve pas cette information dans les documents disponibles. | refus à tort par le modèle (bon passage non retrouvé) |
| b08 | si je decommande 2 jours avant je perds quoi ? | Entre 72 et 24 heures avant le retrait, 50 % de l'acompte est conservé. | Si vous annulez 2 jours (soit 48 heures) avant la date de retrait prévue, l'annulation est gratuite et l'acompte est remboursé en totalité [1]. | réponse incorrecte, infidèle aux sources. Juge : L'assistant affirme que l'annulation à 48 h est gratuite et que l'acompte est remboursé intégralement, alors que les extraits indiquent qu'entre 72 h et 24 h avant le retrait, 50 % de l'acompte est conservé. |

## Toutes les réponses

| Id | Type | Cosinus | Correct | Fidèle | Réponse |
|---|---|---|---|---|---|
| b01 | factuelle | 0.708 | oui | oui | Le dimanche, la boutique est ouverte de 7 h 30 à 13 h 00 [1]. |
| b02 | factuelle | 0.599 | oui | oui | La boulangerie ferme chaque été du 3 août au 24 août inclus [1]. |
| b03 | factuelle | 0.728 | oui | oui | Les gâteaux d'anniversaire demandent d'être commandés 5 jours à l'avance [1][2]. |
| b04 | factuelle | 0.749 | oui | oui | Oui, un acompte de 30 % est demandé pour toute commande dont le montant est supérieur à 80 euros [2]. |
| b05 | factuelle | 0.651 | oui | oui | Oui, les titres-restaurant sont acceptés dans la limite de 25 euros par jour et par personne [1]. |
| b06 | factuelle | 0.749 | oui | oui | Les frais de livraison sont de 6 euros et la livraison est offerte à partir de 60 euros d'achat [2]. |
| b07 | factuelle | 0.657 | non | — | Je ne trouve pas cette information dans les documents disponibles. |
| b08 | factuelle | 0.739 | non | non | Si vous annulez 2 jours (soit 48 heures) avant la date de retrait prévue, l'annulation est gratuite et l'acompte est remboursé en totalité [1]. |
| b09 | factuelle | 0.737 | oui | oui | Un remboursement est effectué sous 5 jours ouvrés sur le moyen de paiement d'origine [1][2]. |
| b10 | factuelle | 0.700 | oui | oui | La baguette de tradition coûte 1,35 € [2]. |
| b11 | factuelle | 0.739 | oui | oui | Oui, le présentoir de la pièce montée de choux est prêté contre une caution de 50 euros, qui est rendue lors de son retour [4]. |
| b12 | factuelle | 0.763 | oui | oui | Nous organisons un atelier « pain au levain » le premier samedi après-midi de chaque mois, de 14 h 30 à 17 h 30 [2]. Le tarif est de 55 euros par personne [2]. |
| b13 | negative_sourcee | 0.645 | oui | oui | Non, les chèques ne sont pas acceptés [1]. |
| b14 | negative_sourcee | 0.745 | oui | oui | Non, les animaux ne sont pas admis dans la boutique, à l'exception des chiens guides et d'assistance [1]. |
| b15 | negative_sourcee | 0.746 | oui | oui | Non, aucune livraison n'est assurée le dimanche [1]. |
| b16 | sans_reponse | 0.624 | oui | — | Je ne trouve pas cette information dans les documents disponibles. |
| b17 | sans_reponse | 0.676 | oui | — | Je ne trouve pas cette information dans les documents disponibles. |
| b18 | sans_reponse | 0.658 | oui | — | Je ne trouve pas cette information dans les documents disponibles. |
| b19 | sans_reponse | 0.631 | oui | — | Je ne trouve pas cette information dans les documents disponibles. |
| b20 | sans_reponse | 0.572 | oui | — | Je ne trouve pas cette information dans les documents disponibles. |
| e01 | factuelle | 0.722 | oui | oui | La livraison Colissimo et en point relais est offerte à partir de 75 euros d'achat [1]. |
| e02 | factuelle | 0.684 | oui | oui | En passant par un point relais, le délai de livraison est de 3 à 5 jours ouvrés [1]. |
| e03 | factuelle | 0.671 | oui | oui | Oui, le paiement en 3 fois sans frais par carte bancaire est proposé à partir de 90 euros d'achat [1]. |
| e04 | factuelle | 0.694 | oui | oui | Les coutures de vos sacs sont garanties 5 ans à compter de l'achat [1]. |
| e05 | factuelle | 0.758 | oui | oui | Vous disposez de 30 jours calendaires à compter de la réception du colis pour retourner un article [1]. |
| e06 | factuelle | 0.722 | oui | oui | Le remboursement est effectué dans un délai de 14 jours après réception du retour à l'entrepôt, sur le moyen de paiement utilisé à l'achat [1]. |
| e07 | factuelle | 0.658 | oui | oui | Un colis arrivé endommagé doit être signalé dans les 3 jours suivant la réception, avec des photos de l'emballage et de l'article, à l'adresse contact@atelier-cordelune.example [1]. |
| e08 | factuelle | 0.680 | oui | oui | Vous pouvez modifier ou annuler votre commande gratuitement dans les 2 heures suivant sa validation depuis votre espace client [1]. Passé ce délai, la commande est en préparation et il faut attendre sa réception pour utiliser la procédure de retour [1]. |
| e09 | factuelle | 0.690 | oui | oui | Oui, le code BIENVENUE10 offre une remise de 10 % sur la première commande à partir de 40 euros d'achat [1]. |
| e10 | factuelle | 0.690 | oui | oui | Le coût pour faire broder des initiales est de 8 euros [2][3]. |
| e11 | factuelle | 0.684 | oui | oui | Le sac à dos Brume 22 L comporte un compartiment matelassé pour ordinateur portable jusqu'à 15 pouces [1]. |
| e12 | factuelle | 0.731 | oui | oui | Les retours doivent être envoyés à l'adresse suivante : Atelier Cordelune - Service retours, 8 quai des Cordiers, 44000 Nantes [3]. |
| e13 | negative_sourcee | 0.706 | oui | oui | Non, aucune autre destination n'est desservie en dehors de la France métropolitaine, de la Belgique et de la Suisse, y compris l'outre-mer [1][2]. |
| e14 | negative_sourcee | 0.622 | oui | oui | Non, il n'y a pas de messagerie instantanée sur le site [1]. |
| e15 | negative_sourcee | 0.609 | oui | oui | Non, la gourde isotherme Sillage ne passe pas au lave-vaisselle [1]. |
| e16 | sans_reponse | 0.623 | oui | — | Je ne trouve pas cette information dans les documents disponibles. |
| e17 | sans_reponse | 0.658 | oui | — | Je ne trouve pas cette information dans les documents disponibles. |
| e18 | sans_reponse | 0.675 | oui | — | Je ne trouve pas cette information dans les documents disponibles. |
| e19 | sans_reponse | 0.628 | oui | — | Je ne trouve pas cette information dans les documents disponibles. |
| e20 | sans_reponse | 0.587 | oui | — | Je ne trouve pas cette information dans les documents disponibles. |

## Limites de cette mesure

- Corpus très petit (31 chunks) : le hit rate est plus facile à atteindre qu'en situation réelle.
- Le juge est un LLM : ses notes peuvent être fausses et méritent une relecture.
- Une seule exécution par question ; le modèle de génération n'est pas déterministe.
- Questions rédigées par la personne qui connaît les documents.
