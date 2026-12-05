# DocuQA

**Un assistant qui répond en français aux questions sur les documents d'une PME, cite ses sources et
dit « je ne trouve pas » quand l'information n'y est pas.**

Démo en ligne : bientôt (code d'accès sur demande).

![DocuQA : une réponse avec ses citations](docs/screenshot.png)

**Stack :** Python 3.12 · FastAPI · LangChain · PostgreSQL 16 + pgvector · Gemini (secours Groq) ·
Next.js 16 + TypeScript + Tailwind · Docker · Caddy

## Résultats mesurés

Évaluation sur **40 questions** (fautes, langage familier, questions pièges), notées par un second
modèle (juge Groq) puis relues.

| Mesure | Résultat |
|---|---|
| Hit rate @5 : le bon document est retrouvé | **100 %** (30/30) |
| Exactitude des réponses | **93 %** (28/30) |
| Fidélité aux sources | **97 %** (28/29) |
| Refus correct quand la réponse n'existe pas | **10/10** |

**À lire avec prudence :** les réglages de recherche ont été calibrés sur ce même jeu de questions,
sur un corpus de démonstration très petit (31 passages). Ces chiffres sont donc optimistes. L'une des
deux erreurs est sérieuse : sur un calcul de délai d'annulation, l'assistant a affirmé le contraire du
document. [Rapport détaillé](backend/eval/report.md)

## Essayez avec vos propres documents

Chaque entreprise peut créer un **espace privé**, y déposer ses fichiers (PDF, DOCX, MD, TXT) et les
interroger.

- **Isolation :** un jeton secret, contenu dans un lien privé, ouvre l'espace. Sans lui, l'espace est
  introuvable.
- **Expiration :** l'espace et son contenu sont supprimés après 7 jours, ou immédiatement sur demande.
- **Confidentialité :** la démo utilise l'offre gratuite de Google Gemini, qui peut utiliser les
  données envoyées (en secours, des extraits peuvent aussi être traités par Groq). **N'envoyez aucun
  document confidentiel, personnel ou sensible.**

Les collections de démonstration, deux entreprises fictives, sont en lecture seule.

## Architecture

```mermaid
flowchart LR
    U[Navigateur] -->|HTTPS| C[Caddy]
    C -->|pages| N[Next.js]
    C -->|/api + flux SSE| A[FastAPI]
    A --> P[(PostgreSQL + pgvector)]
    A -->|embeddings et réponses| G[Gemini]
    A -.->|secours : quota, panne, délai| Q[Groq]
```

## Comment ça marche

**Ingestion.** Le texte est extrait page par page, découpé en passages d'environ 1 000 caractères avec
chevauchement, transformé en vecteurs (embeddings) puis enregistré dans Postgres.

**Question.**
1. Une question de suivi (« et pour la Belgique ? ») est reformulée en question complète.
2. **Recherche hybride** dans la seule collection concernée : par le sens (vecteurs) et par les mots
   (plein texte français, sans accents). Les deux classements sont fusionnés par **RRF**
   (*Reciprocal Rank Fusion*) et les 5 meilleurs passages sont retenus.
3. **Seuil :** si rien n'est assez proche, la réponse « je ne trouve pas » part sans appeler le modèle.
4. Un **prompt strict** impose de répondre uniquement à partir des passages et de citer chacun.
5. La réponse s'affiche au fil de l'eau ; chaque **citation** ouvre le passage, le document et la page.

## Choix techniques

| Choix | Raison |
|---|---|
| PostgreSQL + pgvector | une seule base pour les données, les vecteurs et le plein texte |
| Recherche hybride | les vecteurs comprennent les reformulations, le plein texte retrouve les termes exacts |
| RRF | combine des rangs, sans avoir à rendre comparables deux scores différents |
| Vecteurs de 768 dimensions | l'index HNSW de pgvector est limité à 2 000 ; 768 est une taille recommandée par Google |
| Passages de 1 000 caractères | assez courts pour porter un sujet précis ; découpés par page, pour citer juste |
| Pas de secours pour les embeddings | deux modèles produisent des vecteurs incompatibles entre eux |
| Un seul processus serveur | les compteurs de débit vivent en mémoire ; suffisant pour une démo |
| 404 plutôt que 403 sur un espace | « interdit » révélerait que l'espace existe |
| SQL écrit à la main | la recherche hybride reste lisible |

## Sécurité en bref

- Code d'accès exigé sur toutes les routes, sauf le contrôle de santé.
- Jetons d'espace aléatoires, **seule leur empreinte est stockée** ; ils voyagent après le `#` du lien,
  que le navigateur n'envoie pas au serveur.
- Limites de débit et quotas par adresse, par espace et par jour.
- Contrôle de la taille, de l'extension et du contenu des fichiers.
- CORS limité au domaine de production ; base de données injoignable de l'extérieur.
- **Injection de prompt :** les extraits sont présentés au modèle comme des données, jamais comme des
  ordres. Cela réduit le risque sans le garantir.

## Lancer en local

Prérequis : Docker, et deux clés d'API gratuites (Google AI Studio et Groq).

```powershell
git clone https://github.com/JiovaniPro/docuqa docuqa; cd docuqa
Copy-Item .env.example .env   # puis renseigner GOOGLE_API_KEY, GROQ_API_KEY et ACCESS_CODE
docker compose up -d --build
docker compose exec backend python -m scripts.seed
```

Ouvrir http://localhost:3000. Tests : `docker compose exec backend python -m pytest -q`.
Mise en production sur un VPS : [DEPLOY.md](DEPLOY.md).

## Limites connues

- Erreurs possibles sur les raisonnements (calculs de délais) et les écarts de vocabulaire.
- Pas d'OCR : les PDF scannés ne sont pas lus.
- Pas de comptes utilisateurs : qui détient le lien privé détient l'espace.
- Quotas gratuits : une démonstration, pas un service à fort trafic.
- La pile de production a été testée en local, pas encore sur un serveur.
- Agent commercial : la politique d'envoi détecte des motifs, pas le sens. Un montant exact attaché à
  la mauvaise prestation passerait.
- Agent commercial : le secours Groq est limité à 8 000 tokens par minute, moins que ce que demande un
  tour complet. Pendant une panne de Gemini, des conversations finissent « transmises au gérant ».
- Agent commercial : le délai de 90 s d'un tour est vérifié entre deux appels ; un appel en cours peut
  le dépasser.
- Agent commercial : dans une relance, des numéros de citation peuvent accompagner une phrase qui
  n'affirme rien ; ils n'appuient alors aucun fait. La relance est toujours relue par le gérant.

La liste complète : [LIMITES.md](LIMITES.md). Pistes : reranker, OCR, comptes et organisations.

## La suite

DocuQA deviendra la **mémoire documentaire d'un agent commercial** : l'agent interrogera ces documents
pour répondre à des prospects avec des informations vérifiables. Ce projet est en cours.

## English summary

DocuQA is a retrieval-augmented assistant for small businesses: it answers questions in French from
their own documents, cites document and page, and says it does not know when the answer is missing.
Hybrid search (pgvector + Postgres full-text, fused with RRF), streaming answers, Gemini with Groq
fallback, FastAPI and Next.js, deployable with Docker and Caddy.
On a 40-question set: 100% hit rate@5, 93% accuracy, 97% faithfulness, 10/10 correct refusals
(settings were tuned on that same small set, so treat these as optimistic).
Visitors can try their own files in private, token-protected workspaces that expire after 7 days.
Live demo: coming soon.
