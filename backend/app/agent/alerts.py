"""Alerte e-mail au gérant quand une réponse attend sa validation.

Seul e-mail réellement envoyé par le projet : vers un destinataire unique lu dans .env, sans aucune
donnée du prospect, en arrière-plan. Un échec ne change rien au tour de l'agent. Aucun e-mail aux prospects.
"""

import logging
import smtplib
import ssl
import threading
from email.message import EmailMessage

from app import config, db

log = logging.getLogger(__name__)
MAX_PER_DAY = 20
TIMEOUT_S = 10
_running: list[threading.Thread] = []


def enabled() -> bool:
    recipient = config.ALERT_EMAIL_TO
    return bool(recipient and config.SMTP_HOST) and not any(c in recipient for c in ",; ")


def notify(collection_id: int, reasons: list[str]) -> None:
    """Rend la main tout de suite : le compteur, le message et l'envoi se font dans un fil à part."""
    if not enabled():
        return
    thread = threading.Thread(target=_send, args=(collection_id, list(reasons)), daemon=True)
    _running[:] = [t for t in _running if t.is_alive()] + [thread]
    thread.start()


def wait() -> None:
    """Attend les envois en cours (tests, scripts courts)."""
    for thread in list(_running):
        thread.join(TIMEOUT_S * 2)


def _message(slug: str, company: str, reasons: list[str]) -> EmailMessage:
    # Après « : » viennent du texte libre du modèle ou des mots du prospect : on ne garde que l'intitulé.
    kinds = dict.fromkeys(reason.split(" : ")[0] for reason in reasons)
    link = f"{config.CORS_ORIGIN or 'http://localhost:3000'}/c/{slug}/validations"
    mail = EmailMessage()
    mail["Subject"] = f"DocuQA : une réponse attend votre validation ({company})"
    mail["From"] = config.SMTP_USER or "docuqa@localhost"
    mail["To"] = config.ALERT_EMAIL_TO
    listed = "".join(f"\n- {kind}" for kind in kinds)
    mail.set_content(
        f"Une réponse attend votre validation.\n\nEntreprise : {company}\nRaison :{listed}\n\n"
        f"À valider (code d'accès requis) : {link}\n"
    )
    return mail


def _deliver(mail: EmailMessage) -> None:
    secure = config.SMTP_PORT == 465
    server_class = smtplib.SMTP_SSL if secure else smtplib.SMTP
    options = {"context": ssl.create_default_context()} if secure else {}
    with server_class(config.SMTP_HOST, config.SMTP_PORT, timeout=TIMEOUT_S, **options) as server:
        if not secure:
            server.ehlo()
            if server.has_extn("starttls"):
                server.starttls(context=ssl.create_default_context())
                secure = True
        if config.SMTP_USER:
            if not secure:
                raise RuntimeError("Serveur sans chiffrement : identifiants non envoyés.")
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
        server.send_message(mail, to_addrs=[config.ALERT_EMAIL_TO])


def _send(collection_id: int, reasons: list[str]) -> None:
    try:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT c.slug, coalesce(a.nom, c.name) FROM collections c"
                " LEFT JOIN agent_profiles a ON a.collection_id = c.id WHERE c.id = %s AND c.is_demo",
                (collection_id,),
            ).fetchone()
            # Un espace privé appartient à un visiteur : le gérant de l'instance n'a pas à en être averti.
            if row is None or not db.take(conn, "alerte", min(config.ALERT_DAILY_CAP, MAX_PER_DAY)):
                return
        _deliver(_message(row[0], row[1], reasons))
    except Exception as exc:  # le type suffit : le détail d'un serveur SMTP peut citer le compte
        log.error("Alerte non envoyée : %s", type(exc).__name__)
