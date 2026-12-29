"""Pages publiques « achat Paris » de hosman.co : uniquement les faits et le lien.

Les fiches montrent aussi le nom et la photo de l'agent : ils ne sont jamais lus.
"""

import re
from html import unescape

from ..biens import Fiche

SITE = "https://www.hosman.co"
SOURCE = "Hosman"
PAGES = tuple(f"/b/achat-paris-{n}" for n in range(1, 21))

CARTE = re.compile(r'<a [^>]*href="(/a/vente-(?:appartement|duplex|triplex|studio|loft)-[^"?#]+)"[^>]*>(.*?)</a>', re.S)
CHEMIN = re.compile(r"-75(0(?:0[1-9]|1\d|20)|116)-paris-([0-9a-f]+)$")
INDISPONIBLE = re.compile(r"vendu|sous (?:offre|compromis|promesse)", re.I)


def _trouver(motif, textes):
    return next((m for t in textes if (m := re.fullmatch(motif, t))), None)


def lire_page(page):
    """Renvoie les (référence, fiche, lien) des biens à vendre dans Paris."""
    annonces = {}
    for chemin, carte in CARTE.findall(page):
        lieu = CHEMIN.search(chemin)
        textes = [" ".join(unescape(t).split()) for t in re.split(r"<[^>]*>", carte)]
        prix = _trouver(r"(\d[\d ]*) €", textes)
        surface = _trouver(r"(\d+(?:[.,]\d+)?) m²", textes)
        if not (lieu and prix and surface) or any(INDISPONIBLE.search(t) for t in textes):
            continue
        pieces = _trouver(r"(\d+)p", textes)
        etage = _trouver(r"(\d+)(?:er|e) ét\.", textes)
        dpe = _trouver(r"DPE ([A-G])", textes)
        fiche = Fiche(
            prix=int(prix[1].replace(" ", "")),
            surface=float(surface[1].replace(",", ".")),
            arrondissement=int(lieu[1]) % 100,
            pieces=int(pieces[1]) if pieces else None,
            etage=int(etage[1]) if etage else 0 if _trouver("Rdc", textes) else None,
            dpe=dpe[1] if dpe else None,
        )
        annonces[lieu[2]] = (lieu[2], fiche, SITE + chemin)
    return list(annonces.values())
