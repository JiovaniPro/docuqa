"""Couche LLM : chat Gemini (secours Groq), embeddings Gemini, retries et journal llm_calls."""

import contextlib
import logging
import re
import socket
import threading
import time
from contextvars import ContextVar
from functools import lru_cache

from google.genai import Client
from google.genai.types import HttpOptions
from langchain_core.messages import AIMessageChunk
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_groq import ChatGroq
from tenacity import Retrying, retry_if_exception, wait_exponential

from app import config, db

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3  # par fournisseur, sur 429 et 5xx
TIMEOUT_ATTEMPTS = 2  # un délai dépassé coûte cher à l'utilisateur : un seul nouvel essai
# Connexion impossible ou coupée. Par le nom, comme les délais : httpx et httpx2 ont chacun leurs classes.
NETWORK_ERRORS = ("ConnectError", "ReadError", "WriteError", "RemoteProtocolError")
EMBED_BATCH = 50
# Un tour d'agent dépasse la limite gratuite de Groq (8 000 tokens par minute) : on y attend plus.
AGENT_FALLBACK_RETRY = {"attempts": 4, "base_wait": 5}  # attentes de 5, 10 puis 20 s


class LLMUnavailable(Exception):
    """Message affichable à l'utilisateur quand plus aucun fournisseur ne répond."""


# Tour d'agent en cours. Variable de contexte : chaque appel du tour (génération et embeddings des
# recherches) est rattaché à lui sans passer l'identifiant de fonction en fonction.
_run_id: ContextVar[int | None] = ContextVar("agent_run_id", default=None)


@contextlib.contextmanager
def tracking_run(run_id: int):
    token = _run_id.set(run_id)
    try:
        yield
    finally:
        _run_id.reset(token)


class MalformedReply(Exception):
    """Le fournisseur n'a pas su lire ce que le modèle a produit à la place d'un appel d'outil."""


# Les retries intégrés des SDK sont coupés : tenacity les gère, pour journaliser chaque tentative.
@lru_cache
def _gemini(temperature: float) -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=config.LLM_MODEL,
        google_api_key=config.GOOGLE_API_KEY,
        temperature=temperature,
        timeout=config.LLM_TIMEOUT_S,
        max_retries=1,  # 1 = un seul essai (0 voudrait dire "défaut du SDK")
    )


@lru_cache
def _groq(temperature: float) -> ChatGroq:
    return ChatGroq(
        model=config.FALLBACK_LLM_MODEL,
        api_key=config.GROQ_API_KEY,
        temperature=temperature,
        timeout=config.LLM_TIMEOUT_S,
        max_retries=0,
    )


@lru_cache
def _embedder() -> GoogleGenerativeAIEmbeddings:
    # Embedding : un texte transformé en vecteur ; la proximité des vecteurs reflète celle du sens.
    # Le modèle produit 3072 dimensions par défaut, on tronque à 768 (limite HNSW : 2000).
    # La distance cosinus de pgvector ignore la norme : pas besoin de renormaliser.
    embedder = GoogleGenerativeAIEmbeddings(
        model=config.EMBEDDING_MODEL,
        google_api_key=config.GOOGLE_API_KEY,
        output_dimensionality=config.EMBEDDING_DIM,
    )
    # La classe LangChain ne transmet aucun délai (vérifié) : sans ce client, un appel muet bloque
    # indéfiniment. L'API Google attend des millisecondes.
    embedder.client = Client(
        api_key=config.GOOGLE_API_KEY,
        http_options=HttpOptions(base_url=embedder.base_url, timeout=int(config.LLM_TIMEOUT_S * 1000)),
    )
    return embedder


def is_timeout(exc: BaseException | None) -> bool:
    # Par le nom : httpx, httpx2 et groq ont chacun leurs classes (ReadTimeout, APITimeoutError...).
    while exc is not None:
        if type(exc).__name__.endswith(("Timeout", "TimeoutError", "TimeoutException")):
            return True
        exc = exc.__cause__
    return False


def is_retryable(exc: BaseException | None) -> bool:
    """429 (quota), 5xx, panne réseau ou délai dépassé. LangChain enveloppe les erreurs : on remonte
    les causes."""
    if is_timeout(exc):
        return True
    while exc is not None:
        if isinstance(exc, (ConnectionError, socket.gaierror)) or type(exc).__name__ in NETWORK_ERRORS:
            return True
        for attr in ("status_code", "code"):
            status = getattr(exc, attr, None)
            if isinstance(status, int):
                return status == 429 or 500 <= status < 600
        exc = exc.__cause__
    return False


def redact(text: str) -> str:
    """Masque les clés API avant tout affichage ou stockage d'un message d'erreur."""
    # Groq recopie la production ratée du modèle, qui peut contenir des données d'un prospect.
    text = re.sub(r"['\"]failed_generation['\"].*", "…", text, flags=re.DOTALL)
    for key in (config.GOOGLE_API_KEY, config.GROQ_API_KEY):
        if key:
            text = text.replace(key, "***")
    return text[:500]


def _record(operation, provider, model, started, result=None, error=None) -> None:
    usage = getattr(result, "usage_metadata", None) or {}  # absent pour les embeddings
    try:
        with db.connect() as conn:
            conn.execute(
                "INSERT INTO llm_calls (operation, provider, model, input_tokens, output_tokens,"
                " latency_ms, success, error, run_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    operation,
                    provider,
                    model,
                    usage.get("input_tokens"),
                    usage.get("output_tokens"),
                    int((time.perf_counter() - started) * 1000),
                    error is None,
                    redact(f"{type(error).__name__}: {error}") if error else None,
                    _run_id.get(),
                ),
            )
    except Exception:
        log.exception("Écriture llm_calls impossible")  # le journal ne doit pas casser la réponse


def _call(operation, provider, model, fn, attempts=None, base_wait=1, log_success=True):
    """Exécute fn avec backoff sur 429/5xx/panne réseau/délai dépassé. Chaque tentative = une ligne dans llm_calls."""
    # Backoff exponentiel : on attend 1 s puis 2 s... pour laisser le quota ou le serveur se rétablir.
    limit, timeouts = attempts or MAX_ATTEMPTS, 0

    def stop(state) -> bool:
        nonlocal timeouts
        timeouts += is_timeout(state.outcome.exception())
        return state.attempt_number >= limit or timeouts >= TIMEOUT_ATTEMPTS

    retrying = Retrying(
        stop=stop,
        wait=wait_exponential(multiplier=base_wait, max=60),
        retry=retry_if_exception(is_retryable),
        reraise=True,
    )
    for attempt in retrying:
        with attempt:
            started = time.perf_counter()
            try:
                result = fn()
            except Exception as exc:
                _record(operation, provider, model, started, error=exc)
                raise
            if log_success:  # faux en streaming : l'appel n'est fini qu'au dernier morceau
                _record(operation, provider, model, started, result=result)
            return result


def _unavailable() -> LLMUnavailable:
    return LLMUnavailable(
        "Le service d'IA est momentanément indisponible (quota atteint ou panne)."
        " Réessayez dans quelques minutes."
    )


def _with_fallback(run, fallback=True):
    """run(provider, model, client_factory) avec Gemini, puis avec Groq si l'erreur est passagère."""
    try:
        return run("gemini", config.LLM_MODEL, _gemini)
    except Exception as exc:
        if not is_retryable(exc):  # clé invalide, modèle inconnu... : à corriger, pas à masquer
            raise
        if not fallback:
            raise _unavailable() from exc
        log.warning("Gemini indisponible (%s), bascule vers Groq", type(exc).__name__)

    # Fallback : un second fournisseur indépendant prend le relais, avec son propre quota.
    try:
        return run("groq", config.FALLBACK_LLM_MODEL, _groq)
    except Exception as exc:
        if not is_retryable(exc):
            raise
        raise _unavailable() from exc


def chat(messages, operation: str, temperature: float = 0.2):
    """Renvoie un AIMessage (texte dans .text). operation : rewrite | answer | judge."""
    return _with_fallback(
        lambda provider, model, client: _call(
            operation, provider, model, lambda: client(temperature).invoke(messages)
        )
    )


def chat_with_tools(messages, tools, operation: str = "agent", temperature: float = 0.2):
    """Variante de chat() pour l'agent : renvoie (AIMessage avec .tool_calls, fournisseur, modèle).

    tool_choice="any" oblige le modèle à passer par un outil : il ne peut pas répondre à côté.
    """

    def run(provider, model, client):
        bound = lambda: client(temperature).bind_tools(tools, tool_choice="any").invoke(messages)  # noqa: E731
        retry = AGENT_FALLBACK_RETRY if provider == "groq" else {}
        return _call(operation, provider, model, bound, **retry), provider, model

    try:
        return _with_fallback(run)
    except Exception as exc:
        # Groq (gpt-oss) répond parfois en texte libre malgré tool_choice : erreur 400.
        if any(code in str(exc) for code in ("output_parse_failed", "tool_use_failed")):
            raise MalformedReply() from exc
        raise


def stream_chat(messages, operation: str, temperature: float = 0.2, fallback: bool = True):
    """Génère la réponse morceau par morceau.

    Retries et bascule ne sont possibles qu'avant le premier morceau : une fois du texte envoyé
    à l'utilisateur, on ne peut plus recommencer avec un autre modèle.
    """

    def start(provider, model, client):
        def first_chunk():
            started = time.perf_counter()
            chunks = iter(client(temperature).stream(messages))
            return started, chunks, next(chunks, AIMessageChunk(content=""))

        return (provider, model, *_call(operation, provider, model, first_chunk, log_success=False))

    provider, model, started, chunks, total = _with_fallback(start, fallback)
    error = None
    try:
        if total.text:
            yield total.text
        for chunk in chunks:
            total += chunk  # l'addition cumule aussi le décompte des tokens
            if chunk.text:
                yield chunk.text
    except BaseException as exc:  # inclut GeneratorExit : le client a fermé la connexion
        error = exc
        raise
    finally:
        _record(operation, provider, model, started, result=total, error=error)


def judge(messages):
    """Juge de l'évaluation : Groq uniquement, pour que Gemini ne note pas ses propres réponses."""
    try:
        return _call(
            "judge", "groq", config.FALLBACK_LLM_MODEL,
            lambda: _groq(0).bind(response_format={"type": "json_object"}).invoke(messages),
            attempts=5, base_wait=5,
        )
    except Exception as exc:
        if not is_retryable(exc):
            raise
        raise _unavailable() from exc


# Pas de secours pour les embeddings : deux modèles produisent des espaces vectoriels incompatibles.
def _embed(operation: str, fn, **retry):
    try:
        return _call(operation, "gemini", config.EMBEDDING_MODEL, fn, **retry)
    except Exception as exc:
        if not is_retryable(exc):
            raise
        raise _unavailable() from exc


_next_batch_at = 0.0
_pace = threading.Lock()  # plusieurs ingestions en parallèle partagent le même rythme


def _throttle(count: int) -> None:
    """Espace les lots pour rester sous le quota gratuit par minute."""
    # ponytail: limite propre à un processus ; compteur partagé si plusieurs workers.
    global _next_batch_at
    with _pace:
        time.sleep(max(0.0, _next_batch_at - time.monotonic()))
        _next_batch_at = time.monotonic() + count * 60 / config.EMBED_TEXTS_PER_MIN


def embed_docs(texts: list[str]) -> list[list[float]]:
    vectors = []
    for i in range(0, len(texts), EMBED_BATCH):
        batch = texts[i : i + EMBED_BATCH]
        _throttle(len(batch))
        # En tâche de fond on peut patienter : 5, 10, 20, 40 s couvrent un quota à la minute.
        vectors += _embed(
            "embed_docs", lambda: _embedder().embed_documents(batch), attempts=5, base_wait=5
        )
    return vectors


def embed_query(text: str) -> list[float]:
    # LangChain précise task_type (question vs document), ce qui améliore la recherche.
    return _embed("embed_query", lambda: _embedder().embed_query(text))
