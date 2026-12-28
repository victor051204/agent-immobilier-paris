"""Données de marché officielles et analyse d'un bien : prix, loyer, rendement et règles de location."""

import csv
import gzip
import hashlib
import io
import urllib.error
import urllib.request
from datetime import date
from itertools import groupby
from statistics import quantiles

from .biens import anomalies
from .config import (
    DEBAT_DPE,
    FRAIS_ACQUISITION,
    INTERDICTION_DPE,
    LOYER_GELE,
    LOYERS_EMPREINTE,
    LOYERS_MILLESIME,
    SOURCE_DPE,
    SOURCE_LOYERS,
    VENTES_MINIMUM,
)

URL_VENTES = "https://files.data.gouv.fr/geo-dvf/latest/csv/{}/full.csv.gz"
URL_LOYERS = "https://loyerconforme.com/open-data/encadrement-des-loyers/loyers-reference.csv"
COMMANDE = "python -m agent_immobilier marche"


class ErreurMarche(Exception):
    """Données refusées ; les précédentes sont gardées."""


# --- Import ---


def _ouvrir(url):
    return urllib.request.urlopen(url, timeout=60)


def _vente_simple(lignes):
    """(date, prix, surface, pièces, arrondissement) si la vente porte sur un seul appartement parisien."""
    locaux = [x for x in lignes if x["type_local"] and x["type_local"] != "Dépendance"]
    if len(locaux) != 1 or locaux[0]["type_local"] != "Appartement":
        return None
    x = locaux[0]
    if x["nature_mutation"] != "Vente" or not x["code_commune"].startswith("751"):
        return None
    if len({y["valeur_fonciere"] for y in lignes}) != 1:
        return None
    prix, surface = float(x["valeur_fonciere"] or 0), float(x["surface_reelle_bati"] or 0)
    if prix <= 0 or surface < 9:
        return None
    pieces = int(x["nombre_pieces_principales"] or 0) or None
    return x["date_mutation"], prix, surface, pieces, int(x["code_commune"][-2:])


def _lire_ventes(flux):
    with gzip.open(flux) as contenu:
        lignes = csv.DictReader(io.TextIOWrapper(contenu, encoding="utf-8", newline=""))
        ventes = (_vente_simple(list(groupe)) for _, groupe in groupby(lignes, lambda x: x["id_mutation"]))
        return [v for v in ventes if v]


def _deux_ans_avant(jour):
    """Même jour deux ans plus tôt, au format AAAA-MM-JJ ; l'ordre des textes suit celui des dates."""
    return f"{int(jour[:4]) - 2}{jour[4:]}"


def importer_ventes(stockage, aujourdhui, ouvrir=_ouvrir):
    """Remplace les ventes par celles des 24 derniers mois disponibles."""
    ventes, annee = [], aujourdhui.year
    while not ventes or annee >= int(_deux_ans_avant(max(ventes)[0])[:4]):
        try:
            with ouvrir(URL_VENTES.format(annee)) as flux:
                lues = _lire_ventes(flux)
        except urllib.error.HTTPError as erreur:
            # Seules les années les plus récentes peuvent ne pas être encore publiées.
            if erreur.code != 404 or ventes or annee < aujourdhui.year - 1:
                raise
            lues = []
        else:
            if not lues:
                raise ErreurMarche(f"aucune vente lisible pour {annee}")
        ventes += lues
        annee -= 1
    debut = _deux_ans_avant(max(ventes)[0])
    ventes = [v for v in ventes if v[0] > debut]
    stockage.remplacer_ventes(ventes)
    return len(ventes)


def empreinte(loyers):
    return hashlib.sha256("\n".join(sorted(repr(x) for x in loyers)).encode()).hexdigest()


def lire_loyers(flux):
    return [
        (
            x["date_debut"],
            x["date_fin"],
            int(x["quartier_code"]),
            (int(x["quartier_code"]) - 1) // 4 + 1,
            int(x["nombre_pieces"]),
            x["epoque_construction"],
            int(x["meuble"] == "true"),
            float(x["loyer_reference"]),
            float(x["loyer_reference_majore"]),
        )
        for x in csv.DictReader(io.TextIOWrapper(flux, encoding="utf-8-sig", newline=""))
        if x["territoire"] == "paris" and x["millesime"] == LOYERS_MILLESIME
    ]


def importer_loyers(stockage, ouvrir=_ouvrir, attendue=LOYERS_EMPREINTE):
    """N'accepte que les valeurs déjà comparées à la source officielle."""
    with ouvrir(URL_LOYERS) as flux:
        loyers = lire_loyers(flux)
    if empreinte(loyers) != attendue:
        raise ErreurMarche("valeurs différentes de celles vérifiées, à comparer à la source officielle")
    stockage.remplacer_loyers(loyers)
    return len(loyers)


def mettre_a_jour(stockage, aujourdhui=None, ouvrir=_ouvrir):
    """Chaque import est indépendant. Renvoie un texte en cas d'échec, sinon None."""
    echecs = []
    print("Téléchargement des données de marché, plusieurs minutes possibles…", flush=True)
    for nom, importer in (
        ("ventes", lambda: importer_ventes(stockage, aujourdhui or date.today(), ouvrir)),
        ("loyers", lambda: importer_loyers(stockage, ouvrir)),
    ):
        try:
            print(f"{nom} : {importer()} lignes enregistrées", flush=True)
        except (ErreurMarche, OSError, EOFError, KeyError, ValueError) as erreur:
            echecs.append(f"{nom} : import refusé, anciennes données gardées ({erreur or type(erreur).__name__})")
    return "\n".join(echecs) or None


# --- Calculs ---


def fourchette_prix(stockage, arrondissement, surface):
    """(bas, haut, nombre) en €/m², du premier au troisième quartile ; bas et haut absents si trop peu de ventes."""
    prix = [v["prix"] / v["surface"] for v in stockage.ventes(arrondissement, surface * 0.75, surface * 1.25)]
    if len(prix) < VENTES_MINIMUM:
        return None, None, len(prix)
    bas, _, haut = quantiles(prix, n=4, method="inclusive")
    return bas, haut, len(prix)


def fourchette_loyer(loyers, pieces, meuble):
    """(référence la plus basse, majorée la plus haute) en €/m² par mois, ou None."""
    retenus = [x for x in loyers if x["meuble"] == meuble and (not pieces or x["pieces"] == min(pieces, 4))]
    if not retenus:
        return None
    return min(x["reference"] for x in retenus), max(x["majore"] for x in retenus)


def rendement_brut(loyer_mensuel, prix):
    return loyer_mensuel * 12 / (prix * (1 + FRAIS_ACQUISITION))


# --- Texte ---


def _nombre(x):
    return f"{x:,.0f}".replace(",", " ")


def _pourcent(x):
    return f"{x * 100:.1f}".replace(".", ",") + " %"


def _jour(texte):
    return f"{date.fromisoformat(texte):%d/%m/%Y}"


def _partie_prix(bien, stockage):
    titre = "PRIX DU MARCHÉ"
    debut, fin = stockage.periode_ventes()
    if not debut:
        return [titre, f"Données pas encore téléchargées. Sur l'ordinateur du bot : {COMMANDE}"]
    bas, haut, nombre = fourchette_prix(stockage, bien.arrondissement, bien.surface)
    if bas is None:
        return [titre, f"Données insuffisantes : {nombre} ventes comparables, il en faut {VENTES_MINIMUM}."]
    demande = bien.prix / bien.surface
    if demande > haut:
        ecart = f"{_pourcent(demande / haut - 1)} au-dessus du haut de la fourchette"
    elif demande < bas:
        ecart = f"{_pourcent(1 - demande / bas)} en dessous du bas de la fourchette"
    else:
        ecart = "dans la fourchette"
    return [
        titre,
        f"Fourchette : {_nombre(bas)} à {_nombre(haut)} €/m², "
        f"soit {_nombre(bas * bien.surface)} à {_nombre(haut * bien.surface)} €",
        f"Prix demandé : {_nombre(demande)} €/m², {ecart}",
        f"Méthode : {nombre} ventes d'un seul appartement, même arrondissement, surface à ±25 %. "
        "La moitié centrale des prix au m² est retenue.",
        f"Source : ventes publiques DVF, du {_jour(debut)} au {_jour(fin)}. Elles paraissent deux fois "
        "par an et n'indiquent ni étage, ni ascenseur, ni DPE, ni état.",
    ]


def _partie_loyer(bien, stockage, aujourdhui):
    titre = "LOYER ET RENDEMENT BRUT"
    loyers = stockage.loyers(bien.arrondissement, aujourdhui)
    if not loyers:
        return [titre, f"Aucun loyer de référence vérifié pour cette date. Sur l'ordinateur du bot : {COMMANDE}"]
    lignes = [titre]
    for nom, meuble in (("Vide", 0), ("Meublé", 1)):
        trouve = fourchette_loyer(loyers, bien.pieces, meuble)
        if trouve:
            bas, haut = (x * bien.surface for x in trouve)
            lignes.append(
                f"{nom} : {_nombre(bas)} à {_nombre(haut)} € par mois hors charges, rendement "
                f"{_pourcent(rendement_brut(bas, bien.prix))} à {_pourcent(rendement_brut(haut, bien.prix))}"
            )
    portee = "tous les quartiers de l'arrondissement et toutes les époques de construction"
    if not bien.pieces:
        portee += ", et tous les nombres de pièces, car il n'est pas précisé"
    frais = bien.prix * FRAIS_ACQUISITION
    return lignes + [
        f"Calcul : loyer × 12 ÷ ({_nombre(bien.prix)} € + {_nombre(frais)} € de frais d'acquisition, "
        f"estimés à {_pourcent(FRAIS_ACQUISITION)}, à vérifier auprès d'un notaire)",
        "Non déduits : charges, taxe foncière, travaux, périodes sans locataire, impôts et crédit.",
        f"Méthode : du loyer de référence le plus bas au loyer majoré le plus haut, pour {portee}. "
        "C'est une référence réglementaire, pas un loyer garanti.",
        f"Source : {SOURCE_LOYERS}, valeurs du {_jour(loyers[0]['debut'])} au {_jour(loyers[0]['fin'])}.",
    ]


def _partie_regles(bien, stockage, aujourdhui):
    lignes = ["RÈGLES DE LOCATION"]
    limite = INTERDICTION_DPE.get(bien.dpe)
    if limite and limite <= aujourdhui:
        lignes.append(
            f"⚠️ DPE {bien.dpe} : location interdite depuis le {limite:%d/%m/%Y} pour un nouveau bail ou un "
            "renouvellement. Le rendement reste théorique sans travaux."
        )
    elif limite:
        lignes.append(f"⚠️ DPE {bien.dpe} : location interdite à partir du {limite:%d/%m/%Y} sans travaux.")
    elif not bien.dpe:
        lignes.append("DPE non précisé : à demander, car les classes E, F et G limitent la location.")
    else:
        lignes.append(f"DPE {bien.dpe} : pas d'interdiction de louer prévue à ce jour.")
    if bien.dpe in LOYER_GELE:
        lignes.append("Loyer gelé pour les classes F et G : il ne peut pas être augmenté.")
    if bien.dpe is None or bien.dpe in INTERDICTION_DPE:
        lignes.append(DEBAT_DPE)
    lignes.append(f"Source : {SOURCE_DPE}.")
    loyers = stockage.loyers(bien.arrondissement, aujourdhui)
    if loyers:
        lignes.append(
            f"Paris applique l'encadrement des loyers. Valeurs en vigueur jusqu'au {_jour(loyers[0]['fin'])} : "
            "le loyer de base ne peut pas dépasser le loyer majoré du quartier."
        )
    return lignes


def analyser(bien, stockage, aujourdhui):
    champs = (("prix", bien.prix), ("surface", bien.surface), ("arrondissement", bien.arrondissement))
    manquants = [nom for nom, valeur in champs if not valeur]
    if manquants:
        return f"Je ne peux pas analyser le bien #{bien.id}. Il manque : {', '.join(manquants)}."
    if points := anomalies(bien):
        return f"Je n'estime pas le bien #{bien.id} : {', '.join(points)}. Vérifie l'annonce."
    parties = (
        [f"Analyse du bien #{bien.id}"],
        _partie_prix(bien, stockage),
        _partie_loyer(bien, stockage, aujourdhui),
        _partie_regles(bien, stockage, aujourdhui),
        ["Estimations indicatives : ni conseil financier, ni garantie."],
    )
    return "\n\n".join("\n".join(p) for p in parties)
