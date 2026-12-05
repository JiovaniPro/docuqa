"""Lance un passage des relances, avec une horloge avancée pour la démonstration.

Usage : docker compose exec backend python -m scripts.agent_followups --dans-jours 4
Les relances préparées attendent dans la file de validation : rien n'est envoyé.
"""

import argparse
import logging
import sys
from datetime import datetime, timedelta, timezone

from app import db
from app.agent import followups, memory
from scripts import agent_validate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dans-jours", type=int, default=0, help="faire comme si l'on était N jours plus tard")
    args = parser.parse_args()
    logging.basicConfig(level=logging.ERROR, format="%(levelname)s %(message)s")
    db.migrate()
    memory.setup()
    count = followups.run_due(datetime.now(timezone.utc) + timedelta(days=args.dans_jours))
    print(f"Relances lancées : {count}")
    if count:
        agent_validate.pending()
    return 0


if __name__ == "__main__":
    sys.exit(main())
