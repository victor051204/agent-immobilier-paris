"""Relevé de la boîte réservée aux alertes : lecture seule, rien n'est envoyé ni supprimé."""

import asyncio
import imaplib
import logging
import re
import time
from datetime import UTC, datetime, timedelta
from email import message_from_bytes, policy

from .biens import enregistrer_alerte
from .config import JOURS_ACTIVE
from .extraction.alertes import lire_annonces, source_de

journal = logging.getLogger(__name__)

DELAI = 30  # secondes sans réponse du serveur
TAILLE_MAX = 5_000_000  # octets
MESSAGES_MAX = 200  # par relevé ; la suite vient au relevé suivant
INTERVALLE = timedelta(seconds=60)
NOM = "alertes e-mail"
MOIS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class ErreurCourrier(Exception):
    """Réponse inattendue du serveur de messagerie."""


def _verifier(reponse):
    etat, donnees = reponse
    if etat != "OK":
        raise ErreurCourrier
    return donnees


def lire_boite(reglages, validite, dernier, maintenant):
    """Renvoie (validité, dernier numéro, [(date de réception, contenu)]) des nouveaux messages."""
    messages = []
    with imaplib.IMAP4_SSL(reglages.alertes_serveur, timeout=DELAI) as boite:
        boite.login(reglages.alertes_adresse, reglages.alertes_mot_de_passe)
        _verifier(boite.select("INBOX", readonly=True))
        actuelle = int(boite.response("UIDVALIDITY")[1][0] or 0)
        if actuelle != validite:  # première fois, ou boîte recréée : les anciens numéros ne valent plus
            dernier = 0
        if dernier:
            recherche = ("UID", f"{dernier + 1}:*")
        else:
            debut = maintenant - timedelta(days=JOURS_ACTIVE)
            recherche = ("SINCE", f"{debut.day}-{MOIS[debut.month - 1]}-{debut.year}")
        trouves = _verifier(boite.uid("SEARCH", *recherche))[0] or b""
        # « n:* » renvoie toujours le dernier message, même déjà lu.
        numeros = sorted(n for n in map(int, trouves.split()) if n > dernier)[:MESSAGES_MAX]
        for numero in numeros:
            dernier = numero
            entete = _verifier(boite.uid("FETCH", str(numero), "(RFC822.SIZE INTERNALDATE)"))[0]
            taille = re.search(rb"RFC822\.SIZE (\d+)", entete or b"")
            recu = imaplib.Internaldate2tuple(entete or b"")
            if not taille or not recu or int(taille[1]) > TAILLE_MAX:
                continue
            for partie in _verifier(boite.uid("FETCH", str(numero), "(BODY.PEEK[])")):
                if isinstance(partie, tuple):
                    messages.append((datetime.fromtimestamp(time.mktime(recu), UTC), partie[1]))
                    break
    return actuelle, dernier, messages


def _traiter(stockage, reglages, date, contenu):
    message = message_from_bytes(contenu, policy=policy.default)
    source = source_de(message, reglages.alertes_authentification)
    if source is None:
        return
    try:
        corps = message.get_body(("html",))
        annonces = lire_annonces(corps.get_content(), source) if corps else []
    except Exception as erreur:  # un e-mail mal formé ne bloque pas les autres
        journal.warning("E-mail illisible (%s) : %s", source, type(erreur).__name__)
        annonces = []
    for reference, fiche, lien in annonces:
        enregistrer_alerte(stockage, source, reference, fiche, lien, date)
    stockage.noter_reception(source, date, bool(annonces))


class Releveur:
    """Un seul relevé à la fois ; un résultat de moins d'une minute est réutilisé."""

    def __init__(self, reglages, stockage, horloge=None, lire=lire_boite):
        self.reglages, self.stockage, self.lire = reglages, stockage, lire
        self.horloge = horloge or (lambda: datetime.now(UTC))
        self.verrou = asyncio.Lock()
        self.dernier = None  # (date, échecs)

    async def __call__(self):
        """Renvoie les noms des sources en échec."""
        async with self.verrou:
            maintenant = self.horloge()
            if self.dernier is None or maintenant - self.dernier[0] >= INTERVALLE:
                self.dernier = (maintenant, await self._relever(maintenant))
            return self.dernier[1]

    async def _relever(self, maintenant):
        etat = self.stockage.etat_courrier()
        try:
            validite, dernier, messages = await asyncio.to_thread(
                self.lire, self.reglages, etat["validite"], etat["uid"], maintenant
            )
            with self.stockage.transaction():
                for date, contenu in messages:
                    try:
                        _traiter(self.stockage, self.reglages, date, contenu)
                    except (LookupError, TypeError, ValueError) as erreur:  # en-têtes invalides
                        journal.warning("E-mail ignoré : %s", type(erreur).__name__)
                self.stockage.noter_courrier(validite, dernier, maintenant)
        except Exception as erreur:  # le message d'erreur peut contenir l'adresse : seul son type est noté
            journal.error("Relevé des alertes impossible : %s", type(erreur).__name__)
            self.stockage.noter_echec_courrier(maintenant)
            return [NOM]
        return []
