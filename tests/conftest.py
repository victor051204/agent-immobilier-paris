"""Outils communs : réseau bloqué et faux Telegram."""

import asyncio
import json
import socket
from datetime import UTC, datetime

import pytest
from telegram import Update
from telegram.request import BaseRequest

from agent_immobilier.bot import creer_application
from agent_immobilier.config import Reglages
from agent_immobilier.stockage import Stockage

ALICE, BOB, NOUVEAU = 1001, 1002, 9999


@pytest.fixture(autouse=True)
def reseau_bloque(monkeypatch):
    def refuser(*args, **kwargs):
        raise AssertionError("Accès réseau interdit pendant les tests")

    monkeypatch.setattr(socket.socket, "connect", refuser)
    monkeypatch.setattr(socket.socket, "connect_ex", refuser)
    monkeypatch.setattr(socket, "getaddrinfo", refuser)


class FausseRequete(BaseRequest):
    """Remplace l'accès à Telegram et garde ce que le bot aurait envoyé."""

    def __init__(self):
        self.envois = []

    @property
    def read_timeout(self):
        return 1

    async def initialize(self):
        pass

    async def shutdown(self):
        pass

    async def do_request(self, url, method, request_data=None, **kwargs):
        action = url.rsplit("/", 1)[1]
        if action == "getMe":
            resultat = {"id": 1, "is_bot": True, "first_name": "Agent", "username": "agent_test_bot"}
        else:
            donnees = request_data.parameters if request_data else {}
            self.envois.append((action, donnees))
            resultat = True
            if action in ("sendMessage", "editMessageText"):
                resultat = {
                    "message_id": len(self.envois),
                    "date": 0,
                    "chat": {"id": donnees["chat_id"], "type": "private"},
                    "text": donnees["text"],
                }
        return 200, json.dumps({"ok": True, "result": resultat}).encode()


class FauxTelegram:
    """Fait passer des messages par la vraie application, sans réseau."""

    def __init__(self, stockage):
        self.stockage = stockage
        self.requete = FausseRequete()
        self.boucle = asyncio.new_event_loop()
        reglages = Reglages(jeton="1:test", alertes_visibles_par=frozenset({ALICE, BOB}))
        self.maintenant = datetime(2026, 12, 28, 12, tzinfo=UTC)
        self.sources_en_echec, self.releves = [], 0
        self.pendant_releve = None  # message ou bouton reçu au milieu d'une recherche
        self.application = creer_application(
            reglages, stockage, requete=self.requete, horloge=lambda: self.maintenant, releve=self._relever
        )
        self.boucle.run_until_complete(self.application.initialize())
        self.numero = 0

    def fermer(self):
        self.boucle.run_until_complete(self.application.shutdown())
        self.boucle.close()

    @property
    def envois(self):
        return self.requete.envois

    async def _relever(self):
        self.releves += 1
        await asyncio.sleep(0.01)
        if self.pendant_releve:
            await self.application.process_update(self.pendant_releve)
        return self.sources_en_echec

    async def _passer(self, updates):
        for update in updates:
            await self.application.process_update(update)
        # Les recherches tournent en tâche de fond : attendre leur fin.
        # Leurs erreurs sont déjà traitées par le gestionnaire d'erreurs du bot.
        await asyncio.gather(*(asyncio.all_tasks() - {asyncio.current_task()}), return_exceptions=True)

    def _traiter(self, *contenus):
        avant, updates = len(self.envois), []
        for contenu in contenus:
            self.numero += 1
            updates.append(Update.de_json({"update_id": self.numero, **contenu}, self.application.bot))
        self.boucle.run_until_complete(self._passer(updates))
        return "\n".join(d["text"] for a, d in self.envois[avant:] if a in ("sendMessage", "editMessageText"))

    def _message(self, texte, qui, chat):
        message = {
            "message_id": self.numero + 1,
            "date": 0,
            "chat": chat or {"id": qui, "type": "private"},
            "from": {"id": qui, "is_bot": False, "first_name": "X"},
            "text": texte,
        }
        if texte.startswith("/"):
            message["entities"] = [{"type": "bot_command", "offset": 0, "length": len(texte.split()[0])}]
        return message

    def ecrire(self, texte, qui=ALICE, chat=None, genre="message"):
        return self._traiter({genre: self._message(texte, qui, chat)})

    def minute(self):
        """Fait passer la vérification des résumés, comme chaque minute."""
        avant = len(self.envois)
        self.boucle.run_until_complete(self.application.bot_data["envoyer_resumes"]())
        return [(int(d["chat_id"]), d["text"]) for a, d in self.envois[avant:] if a == "sendMessage"]

    def ecrire_ensemble(self, *messages):
        """Messages (texte, personne) reçus sans attendre la fin du traitement du premier."""
        return self._traiter(*({"message": self._message(texte, qui, None)} for texte, qui in messages))

    def toucher(self, donnee, qui=ALICE, chat=None):
        """Appuie sur un bouton à partir de sa donnée brute."""
        return self._traiter(
            {
                "callback_query": {
                    "id": "1",
                    "chat_instance": "1",
                    "from": {"id": qui, "is_bot": False, "first_name": "X"},
                    "data": donnee,
                    "message": self._message("menu", qui, chat),
                }
            }
        )

    def boutons(self):
        """Boutons du dernier message envoyé : libellé -> donnée."""
        for _, donnees in reversed(self.envois):
            if "text" in donnees:
                clavier = donnees.get("reply_markup") or {"inline_keyboard": []}
                if isinstance(clavier, str):
                    clavier = json.loads(clavier)
                return {b["text"]: b["callback_data"] for ligne in clavier["inline_keyboard"] for b in ligne}
        return {}

    def appuyer(self, libelle, qui=ALICE):
        return self.toucher(next(d for t, d in self.boutons().items() if libelle in t), qui)


@pytest.fixture
def stockage(tmp_path):
    base = Stockage(tmp_path / "donnees" / "test.sqlite3")
    yield base
    base.fermer()


@pytest.fixture
def telegram(stockage):
    faux = FauxTelegram(stockage)
    yield faux
    faux.fermer()
