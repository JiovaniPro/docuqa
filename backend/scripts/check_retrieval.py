"""Contrôle de la recherche sur les documents de démo (nécessite le seed ; consomme du quota).

Usage : docker compose exec backend python -m scripts.check_retrieval
"""

import sys
import time

from app import config, retrieval

B, E = "boulangerie-demo", "ecommerce-demo"

# (collection, question, document attendu, page, texte que le bon chunk doit contenir)
QUESTIONS = [
    (B, "Combien de temps à l'avance faut-il commander une pâtisserie ?", "CGV.pdf", 1, "au moins 48 heures"),
    (B, "Jusqu'à quelle distance livrez-vous et combien ça coûte ?", "CGV.pdf", 2, "rayon de 8 kilomètres"),
    (B, "Que se passe-t-il si j'annule ma commande la veille du retrait ?", "annulations-reclamations.docx", 1, "À moins de 24 heures"),
    (B, "Quel est le prix d'un Paris-Brest ?", "fiches-produits.md", 1, "Paris-Brest — 27,00"),
    (B, "À quelle période la boulangerie est-elle fermée l'été ?", "horaires-contact.txt", 1, "du 3 août au 24 août"),
    (E, "À partir de quel montant la livraison est-elle offerte ?", "CGV.pdf", 2, "à partir de 75 euros"),
    (E, "Combien de temps les coutures des sacs sont-elles garanties ?", "CGV.pdf", 3, "garanties 5 ans"),
    (E, "Quels frais sont retenus si je renvoie un article pour être remboursé ?", "politique-retour.md", 1, "4,90 euros"),
    (E, "Quel ordinateur portable rentre dans le sac à dos Brume ?", "fiches-produits.docx", 1, "15 pouces"),
    (E, "Y a-t-il une réduction sur ma première commande ?", "FAQ.md", 1, "BIENVENUE10"),
]

NO_ACCENTS = [
    (E, "delai de livraison en Belgique", "CGV.pdf", 2, "4 à 7 jours"),
    (B, "carte de fidelite patisserie boulangerie : baguette offerte apres combien d'achats", "FAQ.md", 1, "10 baguettes"),
]

OFF_TOPIC = [
    (B, "Quelle est la capitale du Pérou ?"),
    (E, "Comment réparer une fuite sur un lave-linge ?"),
    (E, "Qui a gagné la coupe du monde de football en 1998 ?"),
]


def flat(text: str) -> str:
    return " ".join(text.split()).lower()


def run(title: str, cases: list) -> tuple[int, list[float]]:
    print(f"\n=== {title} ===")
    print("| collection | question | attendu | trouvé en 1er | rang du bon chunk | cosinus max |")
    print("|---|---|---|---|---|---|")
    found, scores = 0, []
    for slug, question, filename, page, needle in cases:
        result = retrieval.search(slug, question)
        rank = next(
            (n for n, h in enumerate(result.ranked, 1)
             if h.filename == filename and h.page == page and flat(needle) in flat(h.content)),
            None,
        )
        found += rank is not None
        scores.append(result.best_similarity)
        first = f"{result.ranked[0].filename} p.{result.ranked[0].page}" if result.ranked else "-"
        print(f"| {slug} | {question} | {filename} p.{page} | {first} | {rank or 'ABSENT'} "
              f"| {result.best_similarity:.3f} |")
        time.sleep(1)  # ménage le quota gratuit
    print(f"Bon chunk dans le top {config.TOP_K} : {found}/{len(cases)}")
    return found, scores


def main() -> int:
    found, good = run("Questions avec réponse", QUESTIONS)
    found_plain, plain = run("Questions sans accents", NO_ACCENTS)

    print("\n=== Questions hors sujet ===")
    bad = []
    for slug, question in OFF_TOPIC:
        result = retrieval.search(slug, question)
        bad.append(result.best_similarity)
        state = "accepté (à tort)" if result.relevant else "rejeté"
        print(f"| {slug} | {question} | {result.best_similarity:.3f} | {state} |")
        time.sleep(1)

    low, high = max(bad), min(good + plain)
    print(f"\nMin des bonnes questions : {high:.3f} | max des hors sujet : {low:.3f}")
    if low < high:
        print(f"Seuil au milieu de l'écart : {(low + high) / 2:.3f}")
    else:
        print("Les deux groupes se chevauchent : aucun seuil ne les sépare parfaitement.")
    rejected = sum(s < config.MIN_SIMILARITY for s in good + plain)
    accepted = sum(s >= config.MIN_SIMILARITY for s in bad)
    print(f"Avec MIN_SIMILARITY={config.MIN_SIMILARITY} : {rejected} bonne(s) question(s) rejetée(s), "
          f"{accepted} hors sujet accepté(s)")
    return int(found < len(QUESTIONS) or found_plain < len(NO_ACCENTS))


if __name__ == "__main__":
    sys.exit(main())
