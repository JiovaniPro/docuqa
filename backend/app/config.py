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
# Délai maximal d'un appel LLM. L'API Gemini refuse une échéance inférieure à 10 s.
LLM_TIMEOUT_S = max(10.0, float(os.getenv("LLM_TIMEOUT_S") or 15))
# Limites par adresse IP (syntaxe slowapi, plusieurs limites séparées par ";").
CHAT_RATE_LIMIT = os.getenv("CHAT_RATE_LIMIT") or "10/minute;100/day"
UPLOAD_RATE_LIMIT = os.getenv("UPLOAD_RATE_LIMIT") or "20/day"
# Origine autorisée à appeler l'API depuis un navigateur (ex. https://exemple.org). Vide = aucune.
CORS_ORIGIN = os.getenv("CORS_ORIGIN", "").rstrip("/")
# Espaces personnels
WORKSPACE_TTL_DAYS = int(os.getenv("WORKSPACE_TTL_DAYS") or 7)
WORKSPACE_CREATIONS_PER_IP = int(os.getenv("WORKSPACE_CREATIONS_PER_IP") or 3)  # par 24 h
WORKSPACE_MAX_DOCUMENTS = int(os.getenv("WORKSPACE_MAX_DOCUMENTS") or 10)
# Passages (~1000 caractères chacun) : par espace, puis pour tous les espaces réunis sur un jour.
WORKSPACE_MAX_CHUNKS = int(os.getenv("WORKSPACE_MAX_CHUNKS") or 200)
DAILY_CHUNK_BUDGET = int(os.getenv("DAILY_CHUNK_BUDGET") or 600)
MAX_ACTIVE_WORKSPACES = int(os.getenv("MAX_ACTIVE_WORKSPACES") or 50)
CLEANUP_INTERVAL_HOURS = float(os.getenv("CLEANUP_INTERVAL_HOURS") or 24)
IP_HASH_SECRET = os.getenv("IP_HASH_SECRET", "")  # vide : le code d'accès sert de secret
TOP_K = int(os.getenv("TOP_K") or 5)
# Agent commercial : garde-fous d'un tour.
AGENT_MAX_LLM_CALLS = int(os.getenv("AGENT_MAX_LLM_CALLS") or 8)
AGENT_MAX_IDENTICAL_CALLS = int(os.getenv("AGENT_MAX_IDENTICAL_CALLS") or 2)  # au-delà : boucle
AGENT_TURN_TIMEOUT_S = float(os.getenv("AGENT_TURN_TIMEOUT_S") or 90)
# Page contact publique (sans code d'accès) : limites par adresse, par conversation et par jour.
CONTACT_RATE_LIMIT = os.getenv("CONTACT_RATE_LIMIT") or "5/minute;30/day"
CONTACT_READ_LIMIT = os.getenv("CONTACT_READ_LIMIT") or "60/minute"
CONTACT_MESSAGES_PER_CONVERSATION = int(os.getenv("CONTACT_MESSAGES_PER_CONVERSATION") or 20)  # par 24 h
AGENT_DAILY_RUNS = int(os.getenv("AGENT_DAILY_RUNS") or 100)  # tous prospects réunis ; protège les quotas
# « Jouer le gérant » dans les coulisses d'une démo : par adresse, puis par jour tous visiteurs confondus.
PLAY_RATE_LIMIT = os.getenv("PLAY_RATE_LIMIT") or "5/minute;30/day"
PLAY_DAILY_CAP = int(os.getenv("PLAY_DAILY_CAP") or 30)
# Alerte e-mail au gérant : désactivée tant que le destinataire ou le serveur sont vides.
ALERT_EMAIL_TO = os.getenv("ALERT_EMAIL_TO", "").strip()
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT") or 587)
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
ALERT_DAILY_CAP = int(os.getenv("ALERT_DAILY_CAP") or 20)  # jamais plus de 20, quoi qu'on écrive
# Relances : fréquence du passage (0 = désactivé) et nombre maximal lancé à chaque passage.
FOLLOWUP_INTERVAL_MINUTES = float(os.getenv("FOLLOWUP_INTERVAL_MINUTES") or 60)
FOLLOWUP_BATCH = int(os.getenv("FOLLOWUP_BATCH") or 5)
MIN_SIMILARITY = float(os.getenv("MIN_SIMILARITY") or 0.55)
