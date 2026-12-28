"""Textes fictifs, écrits pour les tests."""

import pytest

from agent_immobilier.extraction.commun import extraire, extraire_lien

COMPLETE = """Appartement 2 pièces 38 m²
390 000 €
10 263 €/m²
Paris 75011 11e
Au 6ème et dernier étage sans ascenseur, bel appartement de 38,5 m² Carrez avec terrasse de 9 m².
Séjour de 20 m². Cave. Prix hors honoraires : 375 000 €.
Contact : Camille Exemple, 06 00 00 00 00, camille@exemple.fr
Critères
Surface habitable
38 m²
Nombre de pièces
2
Classe énergie
E
GES
B
Charges annuelles de copropriété
1 200 €
"""


def test_annonce_complete():
    f = extraire(COMPLETE)
    assert (f.prix, f.surface, f.arrondissement, f.pieces) == (390000, 38, 11, 2)
    assert (f.etage, f.ascenseur, f.dpe, f.charges_annuelles) == (6, False, "E", 1200)
    assert f.mentions == {"terrasse", "dernier étage", "cave"}


def test_rien_n_est_suppose():
    f = extraire("Bel appartement lumineux, quartier recherché.")
    assert (f.prix, f.surface, f.arrondissement, f.pieces) == (None,) * 4
    assert (f.etage, f.ascenseur, f.dpe, f.charges_annuelles) == (None,) * 4
    assert f.mentions == set()


@pytest.mark.parametrize(
    "champ, texte, attendu",
    [
        ("prix", "Prix : 390.000€ FAI", 390000),
        ("prix", "390\u202f000\u00a0€", 390000),
        ("prix", "450000 euros", 450000),
        ("prix", "Prix de vente : 1 250 000,00 €", 1250000),
        ("prix", "Prix au m² : 11 000 €", None),
        ("prix", "Honoraires : 15 000 € TTC. Prix 400 000 €", 400000),
        ("prix", "Loyer 1 200 €", None),
        ("surface", "Terrasse de 12 m², appartement de 45 m2", 45),
        ("surface", "Surface : 45,2 m²", 45.2),
        ("surface", "DPE 245 kWh/m²/an", None),
        ("arrondissement", "75116 Paris", 16),
        ("arrondissement", "Paris 1er", 1),
        ("arrondissement", "Paris XVIIIe", 18),
        ("arrondissement", "dans le 9ème arrondissement", 9),
        ("arrondissement", "Paris 2 pièces", None),
        ("arrondissement", "Paris 21e", None),
        ("arrondissement", "93100 Montreuil, proche de Paris 20e", None),
        ("pieces", "Studio lumineux", 1),
        ("pieces", "Beau T3", 3),
        ("pieces", "Trois pièces traversant", 3),
        ("pieces", "proche du tram T3, 2 pièces", 2),
        ("pieces", "avec 2 pièces d'eau", None),
        ("etage", "au 4e étage avec ascenseur", 4),
        ("etage", "au premier étage", 1),
        ("etage", "au 5ème sans ascenseur", 5),
        ("etage", "Étage de votre bien\n3\nNombre d'étages dans l'immeuble\n6", 3),
        ("etage", "immeuble de 6 étages", None),
        ("etage", "appartement en rez-de-chaussée", 0),
        ("etage", "local vélo au rez-de-chaussée", None),
        ("etage", "un lot au 2e étage et un autre au 4e étage", None),
        ("ascenseur", "avec ascenseur", True),
        ("ascenseur", "Ascenseur\nOui", True),
        ("ascenseur", "Ascenseur : non", False),
        ("ascenseur", "immeuble sans ascenseur", False),
        ("ascenseur", "pas d'ascenseur", False),
        ("ascenseur", "ascenseur possible, projet d'ascenseur voté", None),
        ("dpe", "DPE : D", "D"),
        ("dpe", "DPE à venir", None),
        ("dpe", "DPE A VENIR", None),
        ("dpe", "DPE vierge", None),
        ("dpe", "Classe énergie A B C D E F G", None),
        ("dpe", "DPE/GES : F/C", "F"),
        ("dpe", "GES : B", None),
        ("charges_annuelles", "charges de copropriété : 150 €/mois", 1800),
        ("charges_annuelles", "Charges trimestrielles : 300 €", 1200),
        ("charges_annuelles", "2 400 € de charges annuelles", 2400),
        ("charges_annuelles", "charges : 150 €", None),
        ("charges_annuelles", "honoraires à la charge du vendeur, taxe foncière 900 €/an", None),
    ],
)
def test_champs(champ, texte, attendu):
    assert getattr(extraire(texte), champ) == attendu


@pytest.mark.parametrize(
    "texte, attendu",
    [
        ("grand balcon, parking en sous-sol", {"balcon", "stationnement"}),
        ("sans balcon ni terrasse, pas de cave", set()),
        ("vue dégagée", {"vue dégagée"}),
        ("jardin privatif", {"jardin"}),
        ("à deux pas du jardin du Luxembourg", set()),
        ("possibilité de créer une terrasse", set()),
        ("parking public à proximité", set()),
        ("avant-dernier étage", set()),
        ("travaux à prévoir", {"travaux"}),
        ("appartement à rénover entièrement", {"travaux"}),
        ("aucun travaux à prévoir", {"sans travaux"}),
        ("travaux récents dans l'immeuble", set()),
        ("vendu loué, locataire en place", {"déjà loué"}),
        ("vendu libre, idéal investisseur", set()),
        ("vente en viager occupé", {"viager"}),
    ],
)
def test_mentions(texte, attendu):
    assert extraire(texte).mentions == attendu


def test_lien_separe_du_texte():
    texte, lien = extraire_lien("Studio https://exemple.fr/ad/75011?utm_source=x&id=3#a.\nParis 75010")
    assert lien == "https://exemple.fr/ad/75011?id=3"
    assert extraire(texte).arrondissement == 10
    assert extraire_lien("sans lien") == ("sans lien", None)
