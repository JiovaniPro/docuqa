"""Recherche hybride : vecteurs (pgvector) + plein texte Postgres, fusionnés par RRF."""

import re
from dataclasses import dataclass

from psycopg.rows import dict_row

from app import config, db, llm

CANDIDATES = 20  # nombre de résultats demandés à chacune des deux recherches
RRF_K = 60

# Similarité cosinus : angle entre le vecteur de la question et celui du chunk (1 = même direction,
# donc même sens). L'opérateur <=> de pgvector donne la distance, soit 1 - similarité.
_SELECT = """
SELECT k.id, d.filename, k.page, k.content, 1 - (k.embedding <=> %(vector)s::vector) AS similarity
FROM chunks k
JOIN documents d ON d.id = k.document_id AND d.status = 'ready' AND d.collection_id = %(collection_id)s
"""

VECTOR_SQL = _SELECT + """
ORDER BY k.embedding <=> %(vector)s::vector
LIMIT %(limit)s
"""

# Recherche plein texte : compare les racines des mots ("livraisons" -> "livraison"), sans accents.
# Elle est précise sur les termes exacts (noms de produits, codes), là où les vecteurs sont flous.
FULLTEXT_SQL = _SELECT + """
CROSS JOIN websearch_to_tsquery('french_unaccent', %(words)s) AS q
WHERE k.tsv @@ q
ORDER BY ts_rank_cd(k.tsv, q) DESC, k.id
LIMIT %(limit)s
"""


@dataclass
class Hit:
    id: int
    filename: str
    page: int
    content: str
    similarity: float
    vector_rank: int | None
    text_rank: int | None
    score: float  # score RRF


@dataclass
class Retrieval:
    best_similarity: float
    ranked: list[Hit]  # les k premiers après fusion, avant le garde-fou (utile pour le debug)

    @property
    def relevant(self) -> bool:
        # Garde-fou "je ne sais pas" : si même le chunk le plus proche est loin, on ne répond pas.
        return self.best_similarity >= config.MIN_SIMILARITY

    @property
    def hits(self) -> list[Hit]:
        """Chunks à donner au LLM ; liste vide = rien de pertinent."""
        return self.ranked if self.relevant else []


def any_word_query(question: str) -> str:
    """websearch_to_tsquery exige par défaut TOUS les mots : une question entière ne trouverait
    presque rien. On les relie par "or" ; le classement favorise les chunks qui en cumulent le plus."""
    return " or ".join(w for w in re.findall(r"\w+", question) if w.lower() != "or")


def rrf(*rankings: list[int], k: int = RRF_K) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion : score = somme de 1 / (k + rang) sur chaque classement.

    On n'utilise que les rangs : inutile de rendre comparables un cosinus et un score plein texte.
    Un élément bien classé par les deux recherches passe devant un élément cité par une seule.
    """
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1 / (k + rank)
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))


def search_documents(collection_id: int | None, query: str, k: int) -> Retrieval:
    """Les k meilleurs passages d'une collection. Ne contrôle pas l'accès : à faire avant d'appeler."""
    params = {
        "collection_id": collection_id,
        "vector": str(llm.embed_query(query)),
        "words": any_word_query(query),
        "limit": CANDIDATES,
    }
    with db.connect() as conn:
        # L'index HNSW filtre la collection après coup : ce mode le fait continuer à chercher
        # jusqu'à obtenir assez de résultats de la bonne collection.
        conn.execute("SET LOCAL hnsw.iterative_scan = strict_order")
        cursor = conn.cursor(row_factory=dict_row)
        by_vector = cursor.execute(VECTOR_SQL, params).fetchall()
        by_text = cursor.execute(FULLTEXT_SQL, params).fetchall()

    rows = {row["id"]: row for row in by_vector + by_text}
    vector_ranks = {row["id"]: i for i, row in enumerate(by_vector, start=1)}
    text_ranks = {row["id"]: i for i, row in enumerate(by_text, start=1)}
    fused = rrf(list(vector_ranks), list(text_ranks))[:k]
    return Retrieval(
        best_similarity=by_vector[0]["similarity"] if by_vector else 0.0,
        ranked=[
            Hit(
                **rows[i],
                vector_rank=vector_ranks.get(i),
                text_rank=text_ranks.get(i),
                score=score,
            )
            for i, score in fused
        ],
    )


def search(slug: str, question: str) -> Retrieval:
    """Pour la ligne de commande et l'évaluation, qui désignent une collection par son nom court."""
    with db.connect() as conn:
        row = conn.execute("SELECT id FROM collections WHERE slug = %s", (slug,)).fetchone()
    # Nom inconnu : aucun passage ne correspond à NULL, le résultat est vide.
    return search_documents(row[0] if row else None, question, config.TOP_K)
