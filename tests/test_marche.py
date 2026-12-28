import csv
import gzip
import io
import urllib.error
from datetime import UTC, date, datetime

import pytest

from agent_immobilier import marche
from agent_immobilier.biens import LOCATION_DPE, Fiche
from agent_immobilier.config import INTERDICTION_DPE
from agent_immobilier.stockage import Stockage

JOUR = date(2026, 12, 28)
COLONNES = (
    "id_mutation date_mutation nature_mutation valeur_fonciere adresse_nom_voie code_commune type_local "
    "surface_reelle_bati nombre_pieces_principales"
).split()


@pytest.fixture
def stockage(tmp_path):
    s = Stockage(tmp_path / "t.sqlite3")
    yield s
    s.fermer()


def ligne(mutation, jour="2025-06-01", nature="Vente", valeur="400000", commune="75111", local="Appartement", m2="40"):
    return [mutation, jour, nature, valeur, "RUE SECRETE", commune, local, m2, "2"]


def fichier(*lignes):
    tampon = io.StringIO()
    csv.writer(tampon).writerows([COLONNES, *lignes])
    return gzip.compress(tampon.getvalue().encode())


def serveur(fichiers):
    demandes = []

    def ouvrir(url):
        annee = int(url.split("/")[-2])
        demandes.append(annee)
        if annee not in fichiers:
            raise urllib.error.HTTPError(url, 404, "absent", None, None)
        return io.BytesIO(fichiers[annee])

    ouvrir.demandes = demandes
    return ouvrir


def remplir(stockage, prix_m2, surface=40.0, arrondissement=11):
    stockage.remplacer_ventes([("2025-06-01", p * surface, surface, 2, arrondissement) for p in prix_m2])


# --- Import des ventes ---


def test_seules_les_ventes_d_un_seul_appartement_parisien_sont_gardees(stockage):
    contenu = fichier(
        ligne("simple"),
        ligne("avec cave"),
        ligne("avec cave", local="Dépendance", m2=""),
        ligne("deux"),
        ligne("deux"),
        ligne("commerce"),
        ligne("commerce", local="Local industriel. commercial ou assimilé"),
        ligne("maison", local="Maison"),
        ligne("echange", nature="Echange"),
        ligne("lyon", commune="69381"),
        ligne("sans prix", valeur=""),
        ligne("minuscule", m2="5"),
        ligne("ancienne", jour="2023-06-01"),
    )
    ouvrir = serveur({2025: contenu, 2024: fichier(ligne("a", "2024-02-01")), 2023: fichier(ligne("b", "2023-06-01"))})
    assert marche.importer_ventes(stockage, JOUR, ouvrir) == 3
    assert ouvrir.demandes == [2026, 2025, 2024, 2023]
    assert stockage.periode_ventes() == ("2024-02-01", "2025-06-01")
    assert tuple(stockage.ventes(11, 0, 99)[0]) == ("2025-06-01", 400000, 40, 2, 11)


def test_import_en_echec_garde_les_anciennes_ventes(stockage):
    remplir(stockage, [10000])
    bon = fichier(ligne("a"))
    for fichiers in ({}, {2025: bon}, {2025: bon[:-20]}, {2025: fichier()}):
        assert "anciennes données gardées" in marche.mettre_a_jour(stockage, JOUR, serveur_complet(fichiers))
        assert len(stockage.ventes(11, 0, 99)) == 1 and stockage.periode_ventes()[0] == "2025-06-01"


def serveur_complet(fichiers):
    ventes = serveur(fichiers)
    return lambda url: io.BytesIO(LOYERS.encode()) if "loyers" in url else ventes(url)


# --- Import des loyers ---

LOYERS = """territoire,millesime,date_debut,date_fin,quartier_code,nombre_pieces,epoque_construction,meuble,loyer_reference,loyer_reference_majore
paris,2026,2026-07-01,2027-06-30,41,2,avant 1946,false,25.0,30.0
paris,2026,2026-07-01,2027-06-30,44,2,après 1990,true,30.0,36.0
paris,2025,2025-07-01,2026-06-30,41,2,avant 1946,false,24.0,28.8
lyon,2026,2026-07-01,2027-06-30,41,2,avant 1946,false,10.0,12.0
"""


def test_loyers_acceptes_seulement_si_identiques_a_ceux_verifies(stockage):
    def ouvrir(url):
        return io.BytesIO(LOYERS.encode())

    with pytest.raises(marche.ErreurMarche):
        marche.importer_loyers(stockage, ouvrir)
    assert stockage.loyers(11, JOUR) == []
    attendue = marche.empreinte(marche.lire_loyers(ouvrir("")))
    assert marche.importer_loyers(stockage, ouvrir, attendue) == 2
    assert [x["quartier"] for x in stockage.loyers(11, JOUR)] == [41, 44]
    assert stockage.loyers(12, JOUR) == []
    assert stockage.loyers(11, date(2027, 7, 1)) == []


# --- Calculs ---


def test_quartiles_et_ventes_comparables(stockage):
    remplir(stockage, [9000 + 100 * i for i in range(21)])
    assert marche.fourchette_prix(stockage, 11, 40) == (9500, 10500, 21)
    assert marche.fourchette_prix(stockage, 11, 32)[2] == 21  # 40 m² = 32 + 25 %
    assert marche.fourchette_prix(stockage, 11, 31)[2] == 0
    assert marche.fourchette_prix(stockage, 12, 40)[2] == 0


@pytest.mark.parametrize("nombre, estime", [(19, False), (20, True)])
def test_aucune_estimation_sous_20_ventes(stockage, nombre, estime):
    remplir(stockage, [10000] * nombre)
    bas, haut, trouve = marche.fourchette_prix(stockage, 11, 40)
    assert (bas is not None, haut is not None, trouve) == (estime, estime, nombre)


def test_fourchette_de_loyer():
    def loyer(pieces, meuble, reference, majore):
        return dict(pieces=pieces, meuble=meuble, reference=reference, majore=majore)

    loyers = [loyer(1, 0, 30, 36), loyer(2, 0, 25, 30), loyer(2, 0, 27, 32.4), loyer(2, 1, 31, 37), loyer(4, 0, 20, 24)]
    assert marche.fourchette_loyer(loyers, 2, 0) == (25, 32.4)
    assert marche.fourchette_loyer(loyers, 2, 1) == (31, 37)
    assert marche.fourchette_loyer(loyers, 6, 0) == (20, 24)  # 4 pièces et plus
    assert marche.fourchette_loyer(loyers, None, 0) == (20, 36)
    assert marche.fourchette_loyer(loyers, 3, 0) is None


def test_rendement_avec_8_pour_cent_de_frais():
    assert marche.rendement_brut(900, 250000) == pytest.approx(0.04)


@pytest.mark.parametrize(
    "dpe, jour, attendu",
    [
        ("G", JOUR, "interdite depuis le 01/01/2025"),
        ("F", JOUR, "interdite à partir du 01/01/2028"),
        ("F", date(2028, 1, 1), "interdite depuis le 01/01/2028"),
        ("E", JOUR, "interdite à partir du 01/01/2034"),
        ("D", JOUR, "pas d'interdiction"),
        (None, JOUR, "DPE non précisé"),
    ],
)
def test_regles_dpe(stockage, dpe, jour, attendu):
    numero = stockage.ajouter_bien(
        Fiche(prix=390000, surface=38.0, arrondissement=11, dpe=dpe), None, datetime(2026, 12, 28, tzinfo=UTC)
    )
    texte = marche.analyser(next(b for b in stockage.biens() if b.id == numero), stockage, jour)
    assert attendu in texte and "vérifié le" in texte
    assert ("Loyer gelé" in texte) == (dpe in ("F", "G"))
    assert ("Parlement" in texte) == (dpe != "D")


def test_dates_dpe_identiques_dans_la_recherche():
    assert all(str(INTERDICTION_DPE[c].year) in texte for c, texte in LOCATION_DPE.items())
    assert INTERDICTION_DPE.keys() == LOCATION_DPE.keys()
