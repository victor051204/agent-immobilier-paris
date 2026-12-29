"""E-mails d'alerte : expéditeur vérifié, puis lecture générique des annonces.

À l'essai : cette lecture n'a encore été confrontée à aucun vrai e-mail. Elle préfère ne rien
retenir plutôt que deviner. Aucun lien n'est ouvert.
"""

import re
from email.utils import getaddresses
from html.parser import HTMLParser
from itertools import islice
from urllib.parse import urlsplit

from .commun import extraire

SOURCES = {
    "leboncoin": "leboncoin.fr",
    "Orpi": "orpi.com",
    "Guy Hoquet": "guy-hoquet.com",
    "Laforêt": "laforet.com",
    "Century 21": "century21.fr",
}

SANS_FIN = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# Un e-mail anormal ne doit pas occuper le bot : au-delà de ces limites, on ne cherche plus.
PROFONDEUR_MAX = 200
NIVEAUX_MAX = 30
MORCEAUX_MAX = 5000
LIENS_PAR_ANNONCE = 10
INVISIBLES = {"head", "script", "style", "title"}
# Rappel de la recherche enregistrée : ses montants ne sont pas ceux d'un bien.
RAPPEL = re.compile(r"\bmax(?:i|imum)?\b|\bmin(?:i|imum)?\b|jusqu.à|votre (?:recherche|alerte)|vos critères", re.I)


def _appartient(hote, domaine):
    hote = (hote or "").lower().rstrip(".")
    return hote == domaine or hote.endswith("." + domaine)


# --- Expéditeur ---


def source_de(message, serveur_de_confiance):
    """Nom de la source si l'expéditeur est connu ET authentifié par notre messagerie, sinon None."""
    adresses = getaddresses([str(x) for x in message.get_all("From", [])])
    if len(adresses) != 1:
        return None
    expediteur = adresses[0][1].rpartition("@")[2].lower()
    source = next((nom for nom, domaine in SOURCES.items() if _appartient(expediteur, domaine)), None)
    # Seul l'en-tête du haut est ajouté par notre messagerie ; les autres peuvent être inventés.
    resultats = message.get_all("Authentication-Results", [])
    if source is None or not resultats:
        return None
    serveur, *controles = re.sub(r"\([^()]*\)", " ", str(resultats[0])).lower().split(";")
    if serveur.split()[:1] != [serveur_de_confiance.lower()]:
        return None
    for controle in controles:
        mots = controle.split()
        valeurs = dict(m.split("=", 1) for m in mots if "=" in m)
        if mots[:1] == ["dmarc=pass"] and valeurs.get("header.from") == expediteur:
            return source
        if mots[:1] == ["dkim=pass"]:
            signataire = valeurs.get("header.d") or valeurs.get("header.i", "").rpartition("@")[2]
            if _appartient(signataire, SOURCES[source]):
                return source
    return None


# --- Annonces ---


class _Noeud:
    def __init__(self, balise, parent):
        self.balise, self.parent = balise, parent
        self.profondeur = parent.profondeur + 1 if parent else 0
        self.morceaux = []  # textes et nœuds, dans l'ordre
        self.references = set()

    def texte(self):
        """Texte du bloc, ou rien s'il est trop gros pour être une seule annonce."""
        sortie, pile = [], [self]
        while pile:
            if len(sortie) > MORCEAUX_MAX:
                return ""
            x = pile.pop()
            if isinstance(x, str):
                sortie.append(x)
            elif x.balise not in INVISIBLES:
                if x.balise != "sup":
                    sortie.append("\n" if x.balise in ("br", "div", "li", "p", "table", "td", "tr") else " ")
                    pile.append(" ")
                pile.extend(reversed(x.morceaux))
        return "".join(sortie)


class _Lecteur(HTMLParser):
    def __init__(self, domaine):
        super().__init__(convert_charrefs=True)
        self.domaine = domaine
        self.courant = _Noeud("", None)
        self.liens = []  # (nœud, référence, lien)

    def handle_starttag(self, balise, attributs):
        noeud = _Noeud(balise, self.courant)
        self.courant.morceaux.append(noeud)
        if balise == "a" and (annonce := _lien_annonce(dict(attributs).get("href"), self.domaine)):
            self.liens.append((noeud, *annonce))
        if balise not in SANS_FIN and noeud.profondeur < PROFONDEUR_MAX:
            self.courant = noeud

    def handle_startendtag(self, balise, attributs):
        self.handle_starttag(balise, attributs)
        if balise not in SANS_FIN:
            self.handle_endtag(balise)

    def handle_endtag(self, balise):
        noeud = self.courant
        while noeud and noeud.balise != balise:
            noeud = noeud.parent
        if noeud and noeud.parent:  # une fermeture sans ouverture est ignorée
            self.courant = noeud.parent

    def handle_data(self, texte):
        self.courant.morceaux.append(re.sub(r"\s+", " ", texte))


def _lien_annonce(lien, domaine):
    """(référence, lien sans paramètres) si le lien mène à une annonce de la source."""
    try:
        url = urlsplit((lien or "").strip())
        hote = url.hostname
    except ValueError:
        return None
    numeros = re.findall(r"\d{6,}", url.path)
    if url.scheme not in ("http", "https") or not _appartient(hote, domaine) or not numeros:
        return None
    return numeros[-1], f"https://{hote}{url.path}"


def _ancetres(noeud):
    while noeud:
        yield noeud
        noeud = noeud.parent


def _fiche(noeuds, reference):
    """Plus petit bloc propre à l'annonce qui la décrit le mieux."""
    fiches = []
    for depart in noeuds[:LIENS_PAR_ANNONCE]:
        for noeud in islice(_ancetres(depart), NIVEAUX_MAX):
            if noeud.references != {reference}:
                break
            lignes = [x for x in noeud.texte().split("\n") if not RAPPEL.search(x)]
            fiches.append(extraire("\n".join(lignes)))
    for champs in (("prix", "surface", "arrondissement"), ("prix", "surface"), ("prix",)):
        for fiche in fiches:
            if all(getattr(fiche, c) is not None for c in champs):
                return fiche
    return None


def lire_annonces(html, source):
    """Liste de (référence, fiche, lien). Une annonce sans prix lisible n'est pas retenue."""
    lecteur = _Lecteur(SOURCES[source])
    lecteur.feed(html)
    lecteur.close()
    annonces = {}
    for noeud, reference, lien in lecteur.liens:
        annonces.setdefault(reference, (lien, []))[1].append(noeud)
        for x in _ancetres(noeud):
            x.references.add(reference)
    lues = ((reference, _fiche(noeuds, reference), lien) for reference, (lien, noeuds) in annonces.items())
    return [(reference, fiche, lien) for reference, fiche, lien in lues if fiche]
