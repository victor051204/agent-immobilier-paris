"""Collecte quotidienne des annonces publiées par le seul site qui ne l'interdit pas.

Une page par arrondissement, une fois par jour, lentement. Un refus du site
n'est jamais contourné : la collecte s'arrête et réessaie des heures plus tard.
"""

import asyncio
import logging
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .biens import enregistrer_alerte
from .config import PARIS
from .extraction.hosman import PAGES, SITE, SOURCE, lire_page

journal = logging.getLogger(__name__)

ROBOT = "agent-immobilier"
DELAI = 30
TAILLE_MAX = 3_000_000
PAUSE = 4  # secondes entre deux pages
REPRISE = timedelta(hours=6)  # après un échec


class ErreurCollecte(Exception):
    pass


def telecharger(adresse):
    requete = Request(adresse, headers={"User-Agent": f"Mozilla/5.0 (compatible; {ROBOT}/0.1)"})
    with urlopen(requete, timeout=DELAI) as reponse:  # un refus (403, 429…) lève une erreur
        if urlsplit(reponse.url).hostname != urlsplit(adresse).hostname:
            raise ErreurCollecte("redirection vers un autre site")
        contenu = reponse.read(TAILLE_MAX + 1)
    if len(contenu) > TAILLE_MAX:
        raise ErreurCollecte("page trop lourde")
    return contenu.decode("utf-8", "replace")


def interdits(robots):
    """Motifs « Disallow » de robots.txt qui visent tous les robots ou celui-ci."""
    motifs, agents, en_tete = [], [], False
    for ligne in robots.splitlines():
        cle, _, valeur = ligne.partition("#")[0].partition(":")
        cle, valeur = cle.strip().lower(), valeur.strip()
        if cle == "user-agent":
            agents = [*agents, valeur.lower()] if en_tete else [valeur.lower()]
            en_tete = True
        elif cle:
            en_tete = False
            if cle == "disallow" and valeur and {"*", ROBOT} & set(agents):
                motif = re.escape(valeur).replace(r"\*", ".*")
                motifs.append(re.compile(motif[:-2] + "$" if motif.endswith(r"\$") else motif))
    return motifs


class Collecteur:
    """Une collecte réussie par jour, heure de Paris ; les autres appels ne font rien."""

    def __init__(self, stockage, horloge=None, lire=telecharger, pause=asyncio.sleep):
        self.stockage, self.lire, self.pause = stockage, lire, pause
        self.horloge = horloge or (lambda: datetime.now(UTC))
        self.verrou = asyncio.Lock()

    def _due(self, maintenant):
        etat = self.stockage.collectes().get(SOURCE)
        if etat is None:
            return True
        if etat["echoue"]:
            return maintenant - etat["echoue"] >= REPRISE
        return etat["reussi"].astimezone(PARIS).date() < maintenant.astimezone(PARIS).date()

    async def __call__(self):
        async with self.verrou:
            maintenant = self.horloge()
            if not self._due(maintenant):
                return
            try:
                nombre = await self._collecter(maintenant)
            except Exception as erreur:
                journal.error("Collecte %s impossible : %s", SOURCE, erreur or type(erreur).__name__)
                self.stockage.noter_echec_collecte(SOURCE, maintenant)
            else:
                journal.info("Collecte %s : %s annonces", SOURCE, nombre)
                self.stockage.noter_collecte(SOURCE, nombre, maintenant)

    async def _collecter(self, maintenant):
        motifs = interdits(await asyncio.to_thread(self.lire, f"{SITE}/robots.txt"))
        if any(m.match(page) for m in motifs for page in PAGES):
            raise ErreurCollecte("le site n'autorise plus les robots sur ces pages")
        references = set()
        for page in PAGES:
            await self.pause(PAUSE)
            annonces = lire_page(await asyncio.to_thread(self.lire, SITE + page))
            with self.stockage.transaction():
                for reference, fiche, lien in annonces:
                    # Une page peu fournie est complétée par des biens d'autres arrondissements.
                    if reference not in references:
                        enregistrer_alerte(self.stockage, SOURCE, reference, fiche, lien, maintenant)
                        references.add(reference)
        if not references:
            raise ErreurCollecte("aucune annonce lisible, le site a peut-être changé")
        return len(references)
