import os

DATABASE_URL = os.environ["DATABASE_URL"]
ACCESS_CODE = os.getenv("ACCESS_CODE", "")  # vide = tout est refusé

# Valeurs vides tolérées au démarrage : l'API (et /api/health) tourne même sans clés.
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")
FALLBACK_LLM_MODEL = os.getenv("FALLBACK_LLM_MODEL", "")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "")
EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM") or 768)  # doit rester égal à vector(768) en base
# Débit d'ingestion : à ajuster selon les limites affichées dans AI Studio.
EMBED_TEXTS_PER_MIN = int(os.getenv("EMBED_TEXTS_PER_MIN") or 80)
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB") or 10)
TOP_K = int(os.getenv("TOP_K") or 5)
MIN_SIMILARITY = float(os.getenv("MIN_SIMILARITY") or 0.55)
