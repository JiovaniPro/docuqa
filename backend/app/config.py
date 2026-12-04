import os

# ponytail: os.environ suffit ; les autres variables seront ajoutées quand une phase en aura besoin.
DATABASE_URL = os.environ["DATABASE_URL"]
