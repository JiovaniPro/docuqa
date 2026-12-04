"""Affiche les chunks retrouvés pour une question.

Usage : docker compose exec backend python -m scripts.debug_search boulangerie-demo "votre question"
"""

import sys

from app import config, retrieval


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    result = retrieval.search(sys.argv[1], sys.argv[2])
    verdict = "pertinent" if result.relevant else "RIEN DE PERTINENT (aucun chunk transmis au LLM)"
    print(f"Meilleur cosinus : {result.best_similarity:.3f} / seuil {config.MIN_SIMILARITY} -> {verdict}\n")
    print("#  document (page)                        cosinus  rang vect.  rang texte  score RRF")
    for n, hit in enumerate(result.ranked, start=1):
        source = f"{hit.filename} (p. {hit.page})"
        print(
            f"{n}  {source:<38} {hit.similarity:.3f}    {hit.vector_rank or '-':<10}  "
            f"{hit.text_rank or '-':<10}  {hit.score:.4f}"
        )
        print(f"   {' '.join(hit.content.split())[:110]}...")


if __name__ == "__main__":
    main()
