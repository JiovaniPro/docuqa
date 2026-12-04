"""Un tour de l'agent, trace affichée étape par étape. Aucun e-mail réel : l'envoi est simulé.

Usage : docker compose exec backend python -m scripts.agent_demo \
          --collection boulangerie-demo --message "Bonjour, vous livrez à Angers ?"
Plusieurs --message successifs prolongent la même conversation.
"""

import argparse
import json
import logging
import sys

from app import db, llm
from app.agent import graph, memory


def short(text: str, limit: int = 220) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "…"


def show(node: str, changes: dict) -> None:
    """Affiche ce qu'un nœud vient d'ajouter à l'état."""
    if node == "agent":
        if "modeles" in changes:
            provider, model = changes["modeles"][-1]
            switch = "  (secours)" if provider == "groq" else ""
            print(f"\n[étape {changes['appels_llm']}] modèle : {model}{switch}")
        for message in changes.get("messages", []):
            if message.type == "ai":
                if message.text.strip():
                    print(f"  note   : {short(message.text)}")
                for call in message.tool_calls:
                    print(f"  appel  : {call['name']} {short(json.dumps(call['args'], ensure_ascii=False))}")
            else:
                print("  réponse sans outil : rappel envoyé au modèle")
    elif node == "politique":
        reasons = changes["raisons"]
        print(f"\n[politique] {'validation : ' + ' ; '.join(reasons) if reasons else 'envoi automatique autorisé'}")
    elif node == "validation":
        print("\n[validation] décision du gérant reçue, le graphe reprend")
    elif node == "envoyer":
        pass
    else:
        for message in changes["messages"]:
            mark = "erreur" if message.status == "error" else "retour"
            print(f"  {mark} : {message.name or '?'} → {short(message.content, 160)}")


def report(conversation_id: int, turn: dict) -> None:
    result = turn["resultat"]
    print("\n" + "=" * 70)
    if result["type"] == "reponse":
        print("RÉPONSE ENVOYÉE (simulation)\n" if turn["envoye"] else "RÉPONSE PROPOSÉE, EN ATTENTE\n")
        print(result["texte"])
        for source in result["citations"]:
            print(f"\n  [{source['n']}] {source['document']}, p. {source['page']} : {short(source['content'], 150)}")
        print(f"\nSujets sensibles signalés par l'agent : {', '.join(result['sujets_sensibles']) or 'aucun'}")
    else:
        print(f"TRANSMIS AU GÉRANT : {result['raison']}")
    if turn["envoye"]:
        with db.connect() as conn:
            final = conn.execute(
                "SELECT auteur, texte FROM messages WHERE run_id = %s", (turn["run_id"],)
            ).fetchone()
        if final and final[1] != result.get("texte"):
            print(f"\nTexte réellement envoyé ({final[0]}) : {final[1]}")
    else:
        approval = turn["approbation"]
        print(f"\nValidation n° {approval['id']} : {' ; '.join(approval['raisons'])}")
        print(f"  docker compose exec backend python -m scripts.agent_validate {approval['id']} --approuver")

    with db.connect() as conn:
        card = conn.execute(
            "SELECT to_jsonb(p) - '{id,collection_id,created_at,updated_at,statut,criteres}'::text[]"
            " FROM prospects p JOIN conversations c ON c.prospect_id = p.id WHERE c.id = %s",
            (conversation_id,),
        ).fetchone()[0]
        run = conn.execute(
            "SELECT statut, nb_etapes, raison_arret, bascule_groq,"
            " round(extract(epoch FROM fin - debut)::numeric, 1) FROM agent_runs WHERE id = %s",
            (turn["run_id"],),
        ).fetchone()
        calls = conn.execute(
            "SELECT count(*) FILTER (WHERE operation = 'agent' AND success),"
            " count(*) FILTER (WHERE operation = 'embed_query' AND success),"
            " count(*) FILTER (WHERE NOT success),"
            " coalesce(sum(input_tokens), 0), coalesce(sum(output_tokens), 0)"
            " FROM llm_calls WHERE run_id = %s",
            (turn["run_id"],),
        ).fetchone()
    known = {name: value for name, value in card.items() if value is not None}
    print(f"\nFiche prospect : {json.dumps(known, ensure_ascii=False)}")
    print(f"Tour {turn['run_id']} : {run[0]}, {run[1]} étape(s), arrêt « {run[2]} », {run[4]} s,"
          f" bascule Groq : {'oui' if run[3] else 'non'}")
    print(f"Appels : {calls[0]} génération, {calls[1]} embedding, {calls[2]} échec(s) ;"
          f" tokens {calls[3]} entrée / {calls[4]} sortie")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--collection", required=True)
    parser.add_argument("--message", required=True, action="append")
    args = parser.parse_args()
    logging.basicConfig(level=logging.ERROR, format="%(levelname)s %(message)s")
    db.migrate()
    memory.setup()
    with db.connect() as conn:
        row = conn.execute("SELECT id FROM collections WHERE slug = %s", (args.collection,)).fetchone()
    if row is None:
        sys.exit(f"Collection inconnue : {args.collection}")
    conversation_id = graph.new_conversation(row[0])
    for message in args.message:
        print(f"\nPROSPECT (conversation {conversation_id}) : {message}")
        try:
            turn = graph.run_turn(conversation_id, message, on_update=show)
        except Exception as exc:
            print(llm.redact(f"Échec du tour : {type(exc).__name__}: {exc}"))
            return 1
        report(conversation_id, turn)
    return 0


if __name__ == "__main__":
    sys.exit(main())
