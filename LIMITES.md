# Limites connues (à reprendre dans la section « Limites » du README, phase 9)

- **Un document parasite peut dégrader une réponse.** Il occupe une des 5 places du top 5 et peut
  évincer le bon chunk (observé en phase 5 avec le test d'injection : le tarif des croissants,
  classé 5e, avait disparu de la réponse).
- **Le modèle de secours cite moins finement.** Groq peut mettre un seul `[1]` en fin de liste au
  lieu d'une citation par affirmation.
- **Pas de reprise après le début d'une réponse.** Retries et bascule ne jouent qu'avant le premier
  morceau ; une coupure ensuite produit seulement un événement `error`.
- **Erreurs de raisonnement sur les délais.** « Décommander 2 jours avant » : le modèle ne place pas
  48 h dans la tranche « entre 72 h et 24 h » et annonce une annulation gratuite (évaluation, b08).
- **Écart de vocabulaire.** « Payer plus tard » ne fait pas le lien avec « paiement sur facture à 30
  jours » : passage classé 6e, et refus même lorsqu'il est fourni (évaluation, b07).
- **Négation déduite à tort.** Avec davantage d'extraits, « spécialisée dans les sacs » a suffi pour
  répondre « Non » à une question sur les vélos électriques (évaluation, e16 avec top 6).
- **Délai réseau non couvert.** Un délai dépassé côté Gemini ne déclenche ni nouvel essai ni bascule
  (seuls 429 et 5xx le font) : l'utilisateur reçoit un événement `error`.
