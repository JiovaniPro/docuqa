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
- **Délai dépassé : bascule lente dans le pire cas.** Trois essais de `LLM_TIMEOUT_S` (20 s) avant
  de passer à Groq, soit environ une minute. Après le premier morceau de réponse, aucune bascule.
- **Un seul processus serveur.** Compteurs de débit, rythme des embeddings et reprise des documents
  interrompus vivent en mémoire. Les compteurs repartent de zéro à chaque redémarrage.
- **Limites par adresse IP.** Des visiteurs derrière la même adresse partagent le quota ; un
  attaquant disposant de nombreuses adresses le contourne.
- **Code d'accès unique.** Pas de limite sur les essais de code : il doit être long et aléatoire.
  Toute personne qui le possède peut créer des collections et supprimer les documents de démo.
- **Taille des documents.** Rien ne borne le nombre de chunks : un gros fichier texte peut épuiser le
  quota quotidien d'embeddings.
- **Ingestion interrompue.** Au redémarrage, le document passe en erreur ; il faut renvoyer le
  fichier, la reprise n'est pas automatique.
- **Sauvegardes locales.** Elles restent sur le même serveur tant qu'on ne les copie pas ailleurs, et
  ne sont pas chiffrées.
- **Pas de surveillance.** Aucune alerte en cas de panne, de disque plein ou de quota épuisé.
- **Déploiement non encore éprouvé.** La pile de production n'a été testée qu'en local (certificat
  interne) ; `DEPLOY.md` n'a pas été exécuté sur un serveur.
