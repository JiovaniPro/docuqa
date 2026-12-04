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
