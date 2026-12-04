# Posts de lancement

Brouillons à relire et à ajuster à votre voix.

## Version courte

J'ai construit DocuQA, un assistant qui répond aux questions à partir des documents d'une entreprise.

Il cite sa source (document et page), et quand l'information n'y est pas, il le dit.

Test sur 40 questions : 93 % de réponses exactes pour les 30 qui ont une réponse, et 10 refus corrects
sur les 10 qui n'en ont pas. Avec une réserve importante : le système a été réglé sur ce même jeu, sur
de petits documents fictifs.

La leçon principale : « ça a l'air de marcher » ne veut rien dire tant qu'on n'a pas mesuré.

Démo en ligne : bientôt. Le code : https://github.com/JiovaniPro/docuqa

Quelle question poseriez-vous en premier à vos propres documents ?

## Version détaillée

Dans beaucoup de PME, la réponse existe déjà : dans les conditions de vente, la FAQ ou une fiche
produit. Encore faut-il la retrouver.

J'ai construit DocuQA pour cela : on dépose ses documents, on pose une question en français, et la
réponse arrive avec le document et la page d'où elle vient.

Ce que j'ai appris en le construisant :

1. Mesurer change tout. J'ai constitué un jeu de 40 questions, avec des fautes, du langage familier et des pièges.
Résultat : le bon document est retrouvé pour chaque question qui a une réponse, 93 % des réponses sont
exactes, et les 10 questions sans réponse sont toutes refusées. J'ai réglé le système sur ce même jeu,
sur un petit corpus fictif : ces chiffres sont donc optimistes.

2. Les erreurs sont plus instructives que les réussites. À « si je décommande 2 jours avant, je perds
quoi ? », l'assistant a répondu que c'était gratuit. Le document disait le contraire : 48 heures
tombent dans la tranche où la moitié de l'acompte est retenue. Une réponse fausse, avec une citation.
C'est pour cela qu'il faut pouvoir vérifier la source en un clic.

3. Chercher par le sens ne suffit pas. Je combine une recherche par le sens et une recherche par les
mots : la première comprend les reformulations, la seconde retrouve un nom de produit exact.

4. Savoir dire « je ne sais pas » est une fonctionnalité. Mais il faut distinguer « le document dit
non » de « le document n'en parle pas ».

5. La mise en ligne est un travail à part entière : limites de débit, espaces privés qui expirent,
sauvegardes, et un modèle de secours quand le premier ne répond plus.

Vous pouvez créer un espace privé et l'essayer avec vos propres documents (non confidentiels : la démo
repose sur des offres gratuites). L'espace est supprimé après 7 jours.

Démo en ligne : bientôt. Le code et le rapport d'évaluation : https://github.com/JiovaniPro/docuqa

Prochaine étape : en faire la mémoire d'un agent commercial. Si vous travaillez sur ce sujet, ou si
vous avez une idée de cas d'usage dans votre entreprise, écrivez-moi.
