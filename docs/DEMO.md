# Script de la vidéo de démonstration (60 secondes)

## Avant d'enregistrer

1. `docker compose up -d`, puis ouvrir http://localhost:3000 et saisir le code d'accès **avant** de
   lancer l'enregistrement.
2. Fenêtre en 1280 × 800, zoom du navigateur à 110 %, notifications coupées, favoris masqués.
3. Créer sur le Bureau le fichier `tarifs-garage.txt` avec ce contenu (fictif) :

   ```
   Garage des Deux Ponts - Tarifs (document fictif)
   La vidange complète coûte 79 euros, filtre à huile compris. Elle dure environ 45 minutes.
   Le contrôle des freins est offert pour toute vidange.
   Le garage est ouvert du lundi au vendredi de 8 h à 18 h.
   ```

4. **À masquer au montage :** le lien privé (il donne accès à l'espace) et tout ce qui montre le code
   d'accès ou le fichier `.env`.
5. Faire une répétition : une réponse prend de 2 à 8 secondes. Les attentes se coupent ou s'accélèrent
   au montage. En cas d'erreur « service indisponible », reprendre la prise.
6. Une création d'espace compte dans la limite de 3 par 24 h : prévoir `WORKSPACE_CREATIONS_PER_IP=10`
   dans le `.env` le temps du tournage, puis retirer la ligne.

## Plan par plan

| # | Durée | À l'écran | Texte en surimpression |
|---|---|---|---|
| 1 | 0:00 – 0:05 (5 s) | Page d'accueil : logo, « Vos documents répondent. » | **Posez vos questions à vos documents** |
| 2 | 0:05 – 0:14 (9 s) | Clic sur « Créer mon espace », saisie « Garage des Deux Ponts », case cochée, « Créer l'espace » | Un espace privé en quelques secondes, supprimé après 7 jours |
| 3 | 0:14 – 0:23 (9 s) | Lien privé flouté ; `tarifs-garage.txt` glissé dans la zone ; statut « En cours » puis « Prêt » | Déposez vos fichiers : PDF, Word, texte |
| 4 | 0:23 – 0:35 (12 s) | Onglet Discussion : « Combien coûte une vidange et combien de temps ça prend ? » ; réponse qui s'écrit ; clic sur la citation, panneau ouvert | **Chaque réponse cite sa source** |
| 5 | 0:35 – 0:45 (10 s) | « ← Collections », Atelier Cordelune, clic sur « Livrez-vous au Japon ? » ; réponse « Non… » avec citations | Quand le document dit non, il répond non |
| 6 | 0:45 – 0:54 (9 s) | Même démo : taper « Vendez-vous des vélos électriques ? » ; « Je ne trouve pas cette information… » | **Et quand il ne sait pas, il le dit** |
| 7 | 0:54 – 1:00 (6 s) | Carton final : logo sur fond marine `#092C50` | Test de 40 questions : 93 % d'exactitude, 10 refus corrects sur 10 · Démo en ligne : bientôt |

**Total : 60 secondes.**

## Voix off facultative

> « DocuQA répond aux questions à partir de vos documents. Je crée un espace, je dépose mes tarifs, et
> je pose ma question : la réponse arrive avec sa source. Si le document dit non, il répond non. Et si
> l'information n'y est pas, il le dit, au lieu d'inventer. »

## Contrôle après tournage

- Le lien privé et le code d'accès ne sont lisibles sur aucune image.
- Seuls des documents fictifs apparaissent.
- Supprimer l'espace créé (« Supprimer mon espace »).
