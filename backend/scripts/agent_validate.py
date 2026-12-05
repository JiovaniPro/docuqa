"""File des validations en ligne de commande (en attendant l'interface).

Usage : docker compose exec backend python -m scripts.agent_validate                 # liste
        ... agent_validate 3 --approuver
        ... agent_validate 3 --modifier "Texte envoyé à la place"
        ... agent_validate 3 --rejeter "Consigne pour la nouvelle proposition"
        ... agent_validate 3 --abandonner            # relance seulement
"""

import argparse
import logging
import sys

from app import db
from app.agent import graph, memory
from scripts import agent_demo


def pending() -> None:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT a.id, col.slug, a.conversation_id, a.raison, a.reponse_proposee,"
            " coalesce(p.score, '—'), (SELECT texte FROM messages m WHERE m.conversation_id = a.conversation_id"
            " AND m.auteur = 'prospect' ORDER BY m.id DESC LIMIT 1)"
            " FROM approvals a JOIN conversations c ON c.id = a.conversation_id"
            " JOIN prospects p ON p.id = c.prospect_id JOIN collections col ON col.id = c.collection_id"
            " WHERE a.decision IS NULL ORDER BY a.created_at"
        ).fetchall()
    if not rows:
        print("Aucune validation en attente.")
    for approval_id, slug, conversation, reason, proposal, score, message in rows:
        print(f"\n#{approval_id}  {slug}, conversation {conversation}, score {score}")
        print(f"  prospect : {agent_demo.short(message)}")
        print(f"  raison   : {reason}")
        print(f"  réponse  : {proposal or '(aucune : à rédiger)'}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("numero", type=int, nargs="?")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--approuver", action="store_true")
    choice.add_argument("--modifier", metavar="TEXTE")
    choice.add_argument("--rejeter", metavar="CONSIGNE")
    choice.add_argument("--abandonner", action="store_true", help="relance : ne pas l'envoyer")
    args = parser.parse_args()
    logging.basicConfig(level=logging.ERROR, format="%(levelname)s %(message)s")
    db.migrate()
    memory.setup()
    if args.numero is None:
        pending()
        return 0
    if args.abandonner:
        try:
            graph.abandon(args.numero)
        except graph.DecisionRefused as exc:
            print(f"Refusé : {exc}")
            return 1
        print("Relance abandonnée.")
        return 0
    if args.approuver:
        decision = {"decision": "approuve"}
    elif args.modifier is not None:
        decision = {"decision": "modifie", "texte": args.modifier}
    elif args.rejeter is not None:
        decision = {"decision": "rejete", "consigne": args.rejeter}
    else:
        parser.error("précisez --approuver, --modifier ou --rejeter")
    with db.connect() as conn:
        row = conn.execute("SELECT conversation_id FROM approvals WHERE id = %s", (args.numero,)).fetchone()
    try:
        turn = graph.decide(args.numero, **decision, on_update=agent_demo.show)
    except graph.DecisionRefused as exc:
        print(f"Refusé : {exc}")
        return 1
    agent_demo.report(row[0], turn)
    return 0


if __name__ == "__main__":
    sys.exit(main())
