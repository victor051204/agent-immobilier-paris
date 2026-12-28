import pytest
from conftest import ALICE, BOB
from test_bot_recherche import ajouter

from agent_immobilier.biens import Fiche


@pytest.fixture
def marche(telegram):
    telegram.stockage.remplacer_ventes([("2025-06-01", 400000 + 1000 * i, 40.0, 2, 11) for i in range(21)])
    telegram.stockage.remplacer_loyers(
        [
            ("2026-07-01", "2027-06-30", 41, 11, 2, "avant 1946", 0, 25.0, 30.0),
            ("2026-07-01", "2027-06-30", 41, 11, 2, "avant 1946", 1, 30.0, 36.0),
        ]
    )


def test_analyse_complete(telegram, marche):
    numero = ajouter(telegram, prix=500000, surface=40.0, dpe="G")
    texte = telegram.ecrire(f"/analyse {numero}")
    for attendu in (
        "Fourchette : 10 125 à 10 375 €/m², soit 405 000 à 415 000 €",
        "Prix demandé : 12 500 €/m², 20,5 % au-dessus",
        "21 ventes",
        "du 01/06/2025 au 01/06/2025",
        "Vide : 1 000 à 1 200 € par mois hors charges, rendement 2,2 % à 2,7 %",
        "Meublé : 1 200 à 1 440 €",
        "500 000 € + 40 000 €",
        "Non déduits",
        "pas un loyer garanti",
        "du 01/07/2026 au 30/06/2027",
        "location interdite depuis le 01/01/2025",
        "reste théorique",
        "ni conseil financier, ni garantie",
    ):
        assert attendu in texte
    assert telegram.ecrire(f"/analyse #{numero}") == texte


@pytest.mark.parametrize("champ", ["prix", "surface", "arrondissement"])
def test_donnee_manquante_nommee_sans_aucun_chiffre(telegram, marche, champ):
    texte = telegram.ecrire(f"/analyse {ajouter(telegram, **{champ: None})}")
    assert f"Il manque : {champ}." in texte and "€" not in texte


def test_prix_incoherent_signale_sans_estimation(telegram, marche):
    texte = telegram.ecrire(f"/analyse {ajouter(telegram, prix=39000)}")
    assert "prix au m² inhabituel" in texte and "€" not in texte


def test_sans_donnees_de_marche_aucun_chiffre_invente(telegram):
    texte = telegram.ecrire(f"/analyse {ajouter(telegram)}")
    assert "agent_immobilier marche" in texte and "€/m²" not in texte and "%" not in texte


def test_trop_peu_de_ventes(telegram, marche):
    texte = telegram.ecrire(f"/analyse {ajouter(telegram, arrondissement=12)}")
    assert "Données insuffisantes : 0 ventes" in texte and "€/m²" not in texte


def test_bien_prive_d_un_autre_indiscernable_d_un_bien_absent(telegram, marche):
    fiche = Fiche(prix=390000, surface=38.0, arrondissement=11)
    numero = telegram.stockage.ajouter_bien(fiche, BOB, telegram.maintenant)
    prive = telegram.ecrire(f"/analyse {numero}", qui=ALICE)
    assert prive.replace(str(numero), "999") == telegram.ecrire("/analyse 999", qui=ALICE)
    assert "PRIX DU MARCHÉ" in telegram.ecrire(f"/analyse {numero}", qui=BOB)


@pytest.mark.parametrize("saisie", ["/analyse", "/analyse abc", "/analyse 1 2", "/analyse -1"])
def test_numero_absent_ou_invalide(telegram, saisie):
    assert "/analyse 12" in telegram.ecrire(saisie)
