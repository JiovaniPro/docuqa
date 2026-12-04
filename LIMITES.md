# Limites connues (à reprendre dans la section « Limites » du README, phase 9)

- **Un document parasite peut dégrader une réponse.** Il occupe une des 5 places du top 5 et peut
  évincer le bon chunk (observé en phase 5 avec le test d'injection : le tarif des croissants,
  classé 5e, avait disparu de la réponse).
- **Le modèle de secours cite moins finement.** Groq peut mettre un seul `[1]` en fin de liste au
  lieu d'une citation par affirmation.
- **Pas de reprise après le début d'une réponse.** Retries et bascule ne jouent qu'avant le premier
  morceau ; une coupure ensuite produit seulement un événement `error`.
