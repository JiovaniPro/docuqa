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
- **Délai dépassé : environ 30 s dans le pire cas.** Deux essais de `LLM_TIMEOUT_S` (15 s) sur
  Gemini avant Groq (31,9 s mesurées avec un serveur muet). Après le premier morceau de réponse,
  aucune bascule. Si Groq est muet lui aussi, il faut compter environ une minute avant l'erreur.
- **Compteurs de débit en mémoire.** Les limites du chat et des uploads repartent à zéro à chaque
  redémarrage du backend. (Les limites des espaces personnels, elles, sont en base.)
- **Un seul processus serveur.** Compteurs de débit, rythme des embeddings et reprise des documents
  interrompus vivent en mémoire.
- **Limites par adresse IP.** Des visiteurs derrière la même adresse partagent le quota ; un
  attaquant disposant de nombreuses adresses le contourne.
- **Code d'accès unique.** Pas de limite sur les essais de code : il doit être long et aléatoire.
- **Taille des documents.** Les espaces personnels sont plafonnés en documents et en passages ; la
  limite est vérifiée après l'extraction du texte.
- **Ingestion interrompue.** Au redémarrage, le document passe en erreur ; il faut renvoyer le
  fichier, la reprise n'est pas automatique.
- **Sauvegardes locales.** Elles restent sur le même serveur tant qu'on ne les copie pas ailleurs, et
  ne sont pas chiffrées.
- **Pas de surveillance.** Aucune alerte en cas de panne, de disque plein ou de quota épuisé.
- **Déploiement non encore éprouvé.** La pile de production n'a été testée qu'en local (certificat
  interne) ; `DEPLOY.md` n'a pas été exécuté sur un serveur.

## Espaces personnels

> **Confidentialité.** Cette démo utilise l'offre gratuite de Google Gemini, qui peut utiliser les
> données envoyées (en secours, des extraits peuvent aussi être traités par Groq). N'envoyez aucun
> document confidentiel, personnel ou sensible. Un espace est supprimé automatiquement après 7 jours.

- **Le lien privé est la seule clé.** Quiconque l'obtient (avec le code d'accès) ouvre l'espace. Il
  ne peut ni être retrouvé ni être révoqué, sauf en supprimant l'espace. Le jeton est gardé en
  `localStorage`, donc lisible par un script injecté dans la page.
- **Expiration.** Un espace expiré devient inaccessible immédiatement, mais n'est effacé qu'au
  nettoyage suivant (au démarrage puis toutes les 24 h).
- **Sauvegardes.** Elles contiennent les espaces : un espace supprimé peut subsister dans les 7
  dernières sauvegardes, et réapparaître après une restauration s'il n'a pas expiré.
- **Quotas.** Les plafonds (200 passages par espace, 600 par jour au total) reposent sur des limites
  gratuites non publiées officiellement : à ajuster d'après AI Studio. Les questions consomment aussi
  le quota d'embeddings sans être comptées dans ce budget. Un quota débité n'est pas rendu si la
  vectorisation échoue.
- **Budget partagé.** Quelques visiteurs (ou un seul avec plusieurs adresses IP) peuvent épuiser le
  budget du jour ou les 50 places d'espaces pour tout le monde.
- **Fichiers.** Les fichiers envoyés ne sont pas conservés : seul leur texte découpé est en base.

