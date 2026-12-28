"""Démarrage : python -m agent_immobilier"""

import logging
import os
import sys

from telegram.error import InvalidToken

from .bot import creer_application
from .config import ErreurReglage, lire_reglages
from .stockage import Stockage


class FormatSansSecret(logging.Formatter):
    """Masque le jeton partout, y compris dans les traces d'erreur."""

    def __init__(self, jeton):
        super().__init__("%(asctime)s %(levelname)s %(name)s : %(message)s")
        self.secret = jeton.partition(":")[2]

    def format(self, record):
        return super().format(record).replace(self.secret, "***")


def main():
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
        creer_application(reglages, stockage).run_polling(
            allowed_updates=["message", "callback_query"], bootstrap_retries=-1
        )
    except InvalidToken:
        return "Telegram refuse TELEGRAM_JETON : vérifie-le auprès de @BotFather."
    finally:
        stockage.fermer()


if __name__ == "__main__":
    sys.exit(main())
