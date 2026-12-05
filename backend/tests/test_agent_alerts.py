"""Alerte e-mail au gérant, contre un faux serveur SMTP local : aucun e-mail réel."""

import email
import socketserver
import threading
import time
from email import policy as mail_policy

import pytest

from app import config
from app.agent import alerts, profiles
from test_agent_api import AUTO, PRICE, api, pending, started  # noqa: F401 (fixtures)
from test_agent_graph import agent, ai, call, propose, search  # noqa: F401 (fixtures)
from test_workspaces import as_, client, database, space, sql  # noqa: F401 (fixtures)


class Smtp(socketserver.StreamRequestHandler):
    def say(self, line):
        self.wfile.write(f"{line}\r\n".encode())

    def handle(self):
        time.sleep(self.server.delay)
        self.say("220 faux")
        recipients = []
        while line := self.rfile.readline().decode().strip():
            command = line.split(" ")[0].upper()
            self.server.commands.append(command)
            if command == "RCPT":
                recipients.append(line.split("<")[1].split(">")[0])
            if command == "DATA":
                self.say("354 go")
                data = []
                while (part := self.rfile.readline()) != b".\r\n":
                    data.append(part)
                self.server.mails.append((recipients, email.message_from_bytes(b"".join(data), policy=mail_policy.default)))
            self.say("221 bye" if command == "QUIT" else "250 ok")
            if command == "QUIT":
                return


@pytest.fixture
def smtp(monkeypatch):
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Smtp)
    server.daemon_threads = True
    server.mails, server.commands, server.delay = [], [], 0
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(config, "ALERT_EMAIL_TO", "gerant@exemple.test")
    monkeypatch.setattr(config, "SMTP_HOST", "127.0.0.1")
    monkeypatch.setattr(config, "SMTP_PORT", server.server_address[1])
    monkeypatch.setattr(config, "ALERT_DAILY_CAP", 20)
    yield server
    alerts.wait()
    server.shutdown()
    server.server_close()


@pytest.fixture
def demo(api):
    sql("TRUNCATE daily_counters")
    profiles.save(api.collection, AUTO.model_copy(update={"nom": "Chez Démo"}))
    return api


def body(mail):
    return mail.get_content()


def test_a_held_reply_alerts_the_manager_and_nobody_else(demo, smtp, monkeypatch):
    monkeypatch.setattr(config, "CORS_ORIGIN", "https://demo.example")
    demo.scenario(
        ai(search(), call("enregistrer_infos_prospect", nom="Zoé Martin", email="zoe@exemple.test")),
        ai(propose(sujets=["devis pour Zoé Martin"], produits=["trampoline"])),
    )
    started(demo, "Zoé Martin, zoe@exemple.test : vous me faites un prix pour un trampoline ?")
    alerts.wait()
    ((recipients, mail),) = smtp.mails
    assert recipients == ["gerant@exemple.test"] and mail["To"] == "gerant@exemple.test"
    assert "Chez Démo" in mail["Subject"]
    text = body(mail)
    assert "Chez Démo" in text and "Demande de prix, remise ou devis" in text
    assert "https://demo.example/c/demo/validations" in text
    everything = mail.as_string() + text
    for secret in ("Zoé", "zoe@", "trampoline", "8 km"):
        assert secret not in everything


def test_an_automatic_reply_sends_no_alert(demo, smtp):
    started(demo)
    alerts.wait()
    assert smtp.mails == []


def test_the_free_text_of_the_agent_stays_out(demo, smtp):
    demo.scenario(ai(call("demander_humain", raison="Mme Zoé Martin veut parler à quelqu'un")))
    started(demo, "Bonjour.")
    alerts.wait()
    text = body(smtp.mails[0][1])
    assert "L'agent demande un humain" in text and "Zoé" not in text


@pytest.mark.parametrize("setting", ["ALERT_EMAIL_TO", "SMTP_HOST"])
def test_alerts_are_off_while_a_setting_is_empty(demo, smtp, monkeypatch, setting):
    monkeypatch.setattr(config, setting, "")
    started(demo, PRICE)
    alerts.wait()
    assert smtp.mails == [] and smtp.commands == []


def test_only_one_recipient_is_accepted(demo, smtp, monkeypatch):
    monkeypatch.setattr(config, "ALERT_EMAIL_TO", "a@exemple.test, b@exemple.test")
    started(demo, PRICE)
    alerts.wait()
    assert smtp.mails == []


@pytest.mark.parametrize("cap, expected", [(0, 0), (2, 2), (500, 20)])
def test_alerts_are_capped_per_day_and_never_above_twenty(demo, smtp, monkeypatch, cap, expected):
    monkeypatch.setattr(config, "ALERT_DAILY_CAP", cap)
    for _ in range(22 if cap > 20 else 4):
        alerts.notify(demo.collection, ["Demande de prix, remise ou devis"])
    alerts.wait()
    assert len(smtp.mails) == expected


def test_private_spaces_do_not_alert_the_owner_of_the_instance(demo, smtp):
    ws = space(demo.owner)
    started(demo, PRICE, slug=ws["slug"])
    alerts.wait()
    assert smtp.mails == []


def test_a_slow_server_never_delays_the_turn(demo, smtp):
    smtp.delay = 3
    before = time.monotonic()
    started(demo, PRICE)
    assert time.monotonic() - before < 2 and len(pending(demo)) == 1
    alerts.wait()
    assert len(smtp.mails) == 1


def test_an_unreachable_server_changes_nothing_to_the_turn(demo, smtp, monkeypatch, caplog):
    monkeypatch.setattr(config, "SMTP_PORT", 1)
    started(demo, PRICE)
    alerts.wait()
    assert len(pending(demo)) == 1 and "Alerte non envoyée" in caplog.text


def test_credentials_are_never_sent_without_encryption(demo, smtp, monkeypatch, caplog):
    monkeypatch.setattr(config, "SMTP_USER", "compte@exemple.test")
    monkeypatch.setattr(config, "SMTP_PASSWORD", "mot-de-passe-secret")
    started(demo, PRICE)
    alerts.wait()
    assert smtp.mails == [] and "AUTH" not in smtp.commands
    assert "mot-de-passe-secret" not in caplog.text
