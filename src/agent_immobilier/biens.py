"""Règles sur les biens : points à signaler, critères, rapprochement, visibilité."""

import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from .config import ETAGE_ELEVE, JOURS_ACTIVE, JOURS_VUE, SEUIL_CHARGES_M2

SOURCE_MANUELLE = "Ajoutée à la main"
SOURCES_PUBLIQUES = ("Hosman",)  # sites relevés directement, visibles par tous
EXTERIEURS = ("terrasse", "balcon", "jardin")
ATOUTS = (*EXTERIEURS, "dernier étage", "vue dégagée", "cave", "stationnement", "sans travaux")
REMARQUES = ("travaux", "déjà loué", "viager")
MENTIONS = ATOUTS + REMARQUES
CRITERES = (
    "budget maximum",
    "surface minimale",
    "arrondissements",
    "pièces",
    "étage",
    "ascenseur",
    "extérieur",
    "classe énergétique",
    "travaux",
)
LOCATION_DPE = {
    "E": "location interdite à partir de 2034",
    "F": "location interdite à partir de 2028",
    "G": "location interdite depuis 2025",
}


@dataclass
class Fiche:
    """Ce qu'une annonce dit d'un bien ; None signifie « non précisé »."""

    prix: int | None = None
    surface: float | None = None
    arrondissement: int | None = None
    pieces: int | None = None
    etage: int | None = None
    ascenseur: bool | None = None
    dpe: str | None = None
    charges_annuelles: int | None = None
    mentions: set = field(default_factory=set)


CHAMPS = tuple(nom for nom in Fiche.__dataclass_fields__ if nom != "mentions")
IDENTITE = ("prix", "surface", "arrondissement", "pieces", "etage")


@dataclass
class Annonce:
    source: str
    lien: str | None
    premiere_reception: datetime
    derniere_reception: datetime


@dataclass
class Bien(Fiche):
    id: int = 0
    ajoute_par: int | None = None
    annonces: list = field(default_factory=list)
    retour: datetime | None = None


@dataclass
class Critere:
    valeur: str
    niveau: str


@dataclass
class Evaluation:
    ecarte_par: list = field(default_factory=list)
    a_verifier: list = field(default_factory=list)
    remplis: int = 0


# --- Points à signaler ---


def nom_etage(etage):
    return {0: "rez-de-chaussée", 1: "1er"}.get(etage, f"{etage}e")


def atouts(f):
    return [m for m in ATOUTS if m in f.mentions] + (["ascenseur"] if f.ascenseur else [])


def vigilances(f, seuil_charges=SEUIL_CHARGES_M2):
    points = []
    if f.etage is not None and f.etage >= ETAGE_ELEVE and f.ascenseur is False:
        points.append(f"{nom_etage(f.etage)} étage sans ascenseur")
    if f.etage == 0:
        points.append("rez-de-chaussée")
    if f.surface and f.surface < 9:
        points.append("surface inférieure à 9 m²")
    if f.dpe in LOCATION_DPE:
        points.append(f"DPE {f.dpe} ({LOCATION_DPE[f.dpe]})")
    if f.charges_annuelles and f.surface and f.charges_annuelles / f.surface > seuil_charges:
        points.append(f"charges élevées ({f.charges_annuelles / f.surface:.0f} €/m² par an)")
    return points + [m for m in REMARQUES if m in f.mentions]


def anomalies(f):
    points = []
    if f.surface and f.surface > 1000:
        points.append("surface inhabituelle")
    if f.prix and f.surface and not 3000 <= f.prix / f.surface <= 40000:
        points.append("prix au m² inhabituel")
    return points


# --- Lecture de ce que l'utilisateur tape ---


def _entier(saisie, mini, maxi):
    m = re.fullmatch(r"(\d+)\s*(?:er|e|[eè]me|nde?|pi[eè]ces?|p)?", saisie)
    if not m or not mini <= int(m[1]) <= maxi:
        raise ValueError(saisie)
    return int(m[1])


def _prix(saisie):
    m = re.fullmatch(r"(\d[\d .,]*?)\s*([km])?\s*(?:€|euros?)?", saisie)
    if not m:
        raise ValueError(saisie)
    if m[2]:
        prix = float(m[1].replace(" ", "").replace(",", ".")) * {"k": 1000, "m": 1_000_000}[m[2]]
    else:
        prix = float(re.sub(r"[ .]", "", m[1]).replace(",", "."))
    if not 10_000 <= prix <= 100_000_000:
        raise ValueError(saisie)
    return round(prix)


def _surface(saisie):
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(?:m2|m²|m)?", saisie)
    if not m or not 1 <= float(m[1].replace(",", ".")) <= 10_000:
        raise ValueError(saisie)
    return float(m[1].replace(",", "."))


def _etage(saisie):
    if saisie in ("rdc", "rez-de-chaussée", "rez de chaussée"):
        return 0
    return _entier(saisie.removesuffix("étage").removesuffix("etage").strip(), 0, 60)


def _oui_non(saisie):
    if saisie not in ("oui", "non"):
        raise ValueError(saisie)
    return saisie == "oui"


def _dpe(saisie):
    if not re.fullmatch("[a-g]", saisie):
        raise ValueError(saisie)
    return saisie.upper()


def _charges(saisie):
    m = re.fullmatch(r"(\d[\d .]*)\s*(?:€|euros?)?\s*(?:(?:/|par)\s*(mois|trimestre|an))?", saisie)
    if not m:
        raise ValueError(saisie)
    return int(re.sub(r"[ .]", "", m[1])) * {"mois": 12, "trimestre": 4}.get(m[2], 1)


LECTEURS = {
    "prix": _prix,
    "surface": _surface,
    "arrondissement": lambda s: _entier(s, 1, 20),
    "pieces": lambda s: _entier(s, 1, 30),
    "etage": _etage,
    "ascenseur": _oui_non,
    "dpe": _dpe,
    "charges_annuelles": _charges,
}


def _propre(saisie):
    return " ".join(saisie.lower().split())


def lire_champ(champ, saisie):
    """Valeur corrigée d'un champ ; « ? » l'efface. ValueError si elle n'est pas comprise."""
    saisie = _propre(saisie)
    return None if saisie == "?" else LECTEURS[champ](saisie)


def lire_critere(nom, saisie):
    """Forme enregistrée d'un critère. ValueError si la saisie n'est pas comprise."""
    s = _propre(saisie)
    if nom == "budget maximum":
        return str(_prix(s))
    if nom == "surface minimale":
        return f"{_surface(s):g}"
    if nom == "arrondissements":
        return ",".join(map(str, sorted({_entier(m, 1, 20) for m in re.split(r"\s*(?:,|;|\bet\b|\s)\s*", s) if m})))
    if nom == "pièces":
        return str(_entier(s, 1, 30))
    if nom == "étage":
        if m := re.fullmatch(r"(?:min(?:imum)?|dès(?: le)?|à partir du?)\s*(.+)", s):
            return f"{_etage(m[1])}-"
        if m := re.fullmatch(r"(?:max(?:imum)?|jusqu'au)\s*(.+)", s):
            return f"-{_etage(m[1])}"
        if m := re.fullmatch(r"(.+?)\s*(?:à|-)\s*(\d+\D*)", s):
            bas, haut = _etage(m[1]), _etage(m[2])
            if bas <= haut:
                return f"{bas}-{haut}"
    if nom == "ascenseur":
        if s == "oui":
            return s
        if m := re.fullmatch(r"(?:dès le |à partir du )?(\d+)\s*(?:e|ème|eme|er)", s):
            return f"dès le {m[1]}e"
    if nom == "extérieur" and s == "oui":
        return s
    if nom == "classe énergétique":
        return _dpe(s)
    if nom == "travaux" and s in ("sans", "sans travaux"):
        return "sans"
    raise ValueError(saisie)


# --- Critères et classement ---


def _remplit(f, nom, valeur):
    """True, False, ou None si l'annonce ne permet pas de savoir."""

    def comparer(donnee, test):
        return None if donnee is None else test(donnee)

    match nom:
        case "budget maximum":
            return comparer(f.prix, lambda x: x <= int(valeur))
        case "surface minimale":
            return comparer(f.surface, lambda x: x >= float(valeur))
        case "arrondissements":
            return comparer(f.arrondissement, lambda x: str(x) in valeur.split(","))
        case "pièces":
            return comparer(f.pieces, lambda x: x >= int(valeur))
        case "étage":
            bas, haut = valeur.split("-")
            return comparer(f.etage, lambda x: int(bas or 0) <= x <= int(haut or 99))
        case "ascenseur":
            if valeur != "oui" and f.etage is not None and f.etage < int(re.search(r"\d+", valeur)[0]):
                return True
            if valeur != "oui" and f.etage is None and f.ascenseur is False:
                return None
            return f.ascenseur
        case "extérieur":
            return True if f.mentions.intersection(EXTERIEURS) else None
        case "classe énergétique":
            return comparer(f.dpe, lambda x: x <= valeur)
        case "travaux":
            return False if "travaux" in f.mentions else True if "sans travaux" in f.mentions else None
    raise ValueError(nom)


def evaluer(f, criteres):
    resultat = Evaluation()
    for nom, critere in criteres.items():
        rempli = _remplit(f, nom, critere.valeur)
        if rempli is None:
            resultat.a_verifier.append(nom)
        elif rempli:
            resultat.remplis += 1
        elif critere.niveau == "indispensable":
            resultat.ecarte_par.append(nom)
    return resultat


def selectionner(biens, criteres):
    """Biens conformes aux critères indispensables, ceux qui en remplissent le plus d'abord."""
    evalues = [(evaluer(b, criteres), b) for b in biens]
    gardes = [(e.remplis, b) for e, b in evalues if not e.ecarte_par]
    return [b for _, b in sorted(gardes, key=lambda x: -x[0])]


def criteres_bloquants(biens, criteres):
    """(critères qui écartent le plus de biens, nombre de biens écartés par chacun)."""
    compte = Counter(nom for b in biens for nom in evaluer(b, criteres).ecarte_par)
    maximum = max(compte.values(), default=0)
    return [nom for nom, n in compte.items() if n == maximum], maximum


# --- Rapprochement et visibilité ---


def _identite(f):
    return tuple(getattr(f, nom) for nom in IDENTITE)


def meme_bien(a, b):
    return None not in _identite(a) and _identite(a) == _identite(b)


def est_active(annonce, maintenant):
    jours = JOURS_VUE if annonce.source in SOURCES_PUBLIQUES else JOURS_ACTIVE
    return maintenant - annonce.derniere_reception < timedelta(days=jours)


def est_public(bien):
    """Relevé sur un site ouvert à tous ; ces annonces ne sont jamais mêlées à celles des e-mails."""
    return bien.ajoute_par is None and bool(bien.annonces) and all(a.source in SOURCES_PUBLIQUES for a in bien.annonces)


def accessible(bien, uid, alertes):
    return bien.ajoute_par == uid or est_public(bien) or (alertes and bien.ajoute_par is None)


def _empreinte(f):
    elements = _identite(f)
    if None in elements:  # trop peu d'informations : tout doit concorder
        elements += (f.ascenseur, f.dpe, f.charges_annuelles, sorted(f.mentions))
    return hashlib.sha256(repr(elements).encode()).hexdigest()[:16]


def _site(lien):
    return urlsplit(lien).hostname if lien else None


def enregistrer_ajout(stockage, uid, fiche, lien, date):
    """Enregistre une annonce collée et renvoie (numéro du bien, vrai s'il est nouveau)."""
    reference = f"{uid}:{lien or _empreinte(fiche)}"
    with stockage.transaction():
        numero = stockage.bien_de_l_annonce(SOURCE_MANUELLE, reference)
        if numero is None:
            for bien in stockage.biens(ajoute_par=uid):
                sites = {_site(a.lien) for a in bien.annonces if a.lien}
                if meme_bien(bien, fiche) and _site(lien) not in sites:
                    numero = bien.id
                    break
        nouveau = numero is None
        if nouveau:
            numero = stockage.ajouter_bien(fiche, uid, date)
        else:
            stockage.completer_bien(numero, fiche, date)
        stockage.ajouter_annonce(SOURCE_MANUELLE, reference, numero, lien, date)
    return numero, nouveau


def enregistrer_alerte(stockage, source, reference, fiche, lien, date):
    """Enregistre une annonce reçue par e-mail ou collectée, et renvoie le numéro du bien."""
    with stockage.transaction():
        numero = stockage.bien_de_l_annonce(source, reference)
        if numero is None:
            for bien in stockage.biens():
                recu_ailleurs = bien.ajoute_par is None and source not in {a.source for a in bien.annonces}
                meme_public = est_public(bien) == (source in SOURCES_PUBLIQUES)
                if recu_ailleurs and meme_public and meme_bien(bien, fiche):
                    numero = bien.id
                    break
        if numero is None:
            numero = stockage.ajouter_bien(fiche, None, date)
        else:
            stockage.completer_bien(numero, fiche, date)
        stockage.ajouter_annonce(source, reference, numero, lien, date)
    return numero


def visibles(stockage, uid, maintenant, alertes=False):
    """Biens actifs de `uid`, des sites publics et, si `alertes`, des e-mails, sans doublon."""
    actifs = [
        b
        for b in stockage.biens()
        if accessible(b, uid, alertes) and any(est_active(a, maintenant) for a in b.annonces)
    ]
    prives = [b for b in actifs if b.ajoute_par == uid]

    def remplace(recu):
        liens = {a.lien for a in recu.annonces if a.lien}
        if any(meme_bien(recu, p) or liens & {a.lien for a in p.annonces} for p in prives):
            return True
        # Même bien sur un site public et par e-mail : le premier connu reste, pour ne pas l'annoncer deux fois.
        return any(
            b.ajoute_par is None and b.id < recu.id and est_public(b) != est_public(recu) and meme_bien(recu, b)
            for b in actifs
        )

    return [b for b in actifs if b.ajoute_par == uid or not remplace(b)]


# --- Nouveautés ---


def prix_change(bien, precedente):
    """Ancien prix montré, s'il est connu et différent du prix actuel."""
    ancien = precedente and precedente["prix_presente"]
    return ancien if ancien and bien.prix and ancien != bien.prix else None


def est_de_retour(bien, precedente):
    return bien.retour is not None and (
        precedente is None or bien.retour > datetime.fromisoformat(precedente["date"])
    )


def nouveautes(stockage, uid, maintenant, alertes=False):
    """Biens conformes jamais montrés à `uid`, ou dont le prix a changé, ou revenus en vente."""

    def est_neuf(bien):
        precedente = stockage.derniere_presentation(uid, bien.id)
        return precedente is None or prix_change(bien, precedente) or est_de_retour(bien, precedente)

    connus = visibles(stockage, uid, maintenant, alertes)
    return [b for b in selectionner(connus, stockage.criteres(uid)) if est_neuf(b)]
