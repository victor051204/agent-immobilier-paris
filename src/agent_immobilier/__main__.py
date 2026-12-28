"""Démarrage : python -m agent_immobilier

Données de marché, à la main : python -m agent_immobilier marche
"""

import asyncio
import logging
import os
import sys

from telegram.error import InvalidToken

from .bot import creer_application
from .config import ErreurReglage, lire_reglages
from .marche import mettre_a_jour
from .stockage import Stockage


journal = logging.getLogger(__name__)


class FormatSansSecret(logging.Formatter):
    """Masque le jeton partout, y compris dans les traces d'erreur."""

    def __init__(self, jeton):
        super().__init__("%(asctime)s %(levelname)s %(name)s : %(message)s")
        self.secret = jeton.partition(":")[2]

    def format(self, record):
        return super().format(record).replace(self.secret, "***")


async def verifier_resumes(envoyer, pause=asyncio.sleep):
    while True:
        try:
            await envoyer()
        except Exception as erreur:
            journal.error("Vérification des résumés : %s", type(erreur).__name__)
        await pause(60)


def programmer_resumes(application):
    """Vérifie les résumés chaque minute, du démarrage à l'arrêt du bot."""
    tache = None

    async def demarrer(application):
        nonlocal tache
        tache = asyncio.create_task(verifier_resumes(application.bot_data["envoyer_resumes"]))

    async def arreter(application):
        if tache:
            tache.cancel()
            await asyncio.wait([tache])

    application.post_init, application.post_stop = demarrer, arreter


def main(arguments=()):
    if arguments and list(arguments) != ["marche"]:
        return "Commande inconnue. Seule commande possible : marche"
    try:
        reglages = lire_reglages(os.environ)
    except ErreurReglage as erreur:
        return f"Réglage à corriger dans le fichier .env : {erreur}"

    sortie = logging.StreamHandler()
    sortie.setFormatter(FormatSansSecret(reglages.jeton))
    logging.basicConfig(level=logging.INFO, handlers=[sortie])
    logging.getLogger("httpx").setLevel(logging.WARNING)  # ses adresses contiennent le jeton

    stockage = Stockage(reglages.chemin_base)
    try:
        if arguments:
            return mettre_a_jour(stockage)
        application = creer_application(reglages, stockage)
        programmer_resumes(application)
        application.run_polling(allowed_updates=["message", "callback_query"], bootstrap_retries=-1)
    except InvalidToken:
        return "Telegram refuse TELEGRAM_JETON : vérifie-le auprès de @BotFather."
    finally:
        stockage.fermer()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
