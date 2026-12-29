"""Démarrage : python -m agent_immobilier

Données de marché, à la main : python -m agent_immobilier marche
"""

import asyncio
import logging
import os
import sys

from telegram.error import InvalidToken

from .bot import creer_application
from .collecte import Collecteur
from .config import ErreurReglage, lire_reglages
from .courrier import Releveur
from .marche import mettre_a_jour
from .stockage import Stockage


journal = logging.getLogger(__name__)


class FormatSansSecret(logging.Formatter):
    """Masque les secrets partout, y compris dans les traces d'erreur."""

    def __init__(self, jeton, *autres):
        super().__init__("%(asctime)s %(levelname)s %(name)s : %(message)s")
        self.secrets = [s for s in (jeton.partition(":")[2], *autres) if s]

    def format(self, record):
        texte = super().format(record)
        for secret in self.secrets:
            texte = texte.replace(secret, "***")
        return texte


async def verifier_resumes(envoyer, pause=asyncio.sleep):
    while True:
        try:
            await envoyer()
        except Exception as erreur:
            journal.error("Vérification des résumés : %s", type(erreur).__name__)
        await pause(60)


async def relever_regulierement(releve, pause=asyncio.sleep, nom="Relevé des alertes"):
    while True:
        try:
            await releve()
        except Exception as erreur:
            journal.error("%s : %s", nom, type(erreur).__name__)
        await pause(15 * 60)


def programmer(application, releve=None, collecte=None):
    """Résumés chaque minute, alertes et collecte vérifiées tous les quarts d'heure, tant que le bot tourne."""
    taches = []

    async def demarrer(application):
        taches.append(asyncio.create_task(verifier_resumes(application.bot_data["envoyer_resumes"])))
        if releve:
            taches.append(asyncio.create_task(relever_regulierement(releve)))
        if collecte:
            taches.append(asyncio.create_task(relever_regulierement(collecte, nom="Collecte quotidienne")))

    async def arreter(application):
        for tache in taches:
            tache.cancel()
        if taches:
            await asyncio.wait(taches)

    application.post_init, application.post_stop = demarrer, arreter


def main(arguments=()):
    if arguments and list(arguments) != ["marche"]:
        return "Commande inconnue. Seule commande possible : marche"
    try:
        reglages = lire_reglages(os.environ)
    except ErreurReglage as erreur:
        return f"Réglage à corriger dans le fichier .env : {erreur}"

    sortie = logging.StreamHandler()
    sortie.setFormatter(FormatSansSecret(reglages.jeton, reglages.alertes_mot_de_passe))
    logging.basicConfig(level=logging.INFO, handlers=[sortie])
    logging.getLogger("httpx").setLevel(logging.WARNING)  # ses adresses contiennent le jeton

    stockage = Stockage(reglages.chemin_base)
    try:
        if arguments:
            return mettre_a_jour(stockage)
        releve = Releveur(reglages, stockage) if reglages.alertes_adresse else None
        collecte = Collecteur(stockage)
        application = creer_application(reglages, stockage, releve=releve, collecte=collecte)
        programmer(application, releve, collecte)
        application.run_polling(allowed_updates=["message", "callback_query"], bootstrap_retries=-1)
    except InvalidToken:
        return "Telegram refuse TELEGRAM_JETON : vérifie-le auprès de @BotFather."
    finally:
        stockage.fermer()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
