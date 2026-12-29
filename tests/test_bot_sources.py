"""/sources, et annonces reçues par e-mail réservées aux personnes choisies."""

import pytest
from conftest import ALICE, NOUVEAU, FauxTelegram

from agent_immobilier.biens import enregistrer_alerte
from agent_immobilier.config import ErreurReglage, lire_reglages
from agent_immobilier.extraction.commun import extraire
from agent_immobilier.stockage import Stockage


@pytest.fixture
def telegram(tmp_path):
    base = Stockage(tmp_path / "base.sqlite3")
    faux = FauxTelegram(base)
    yield faux
    faux.fermer()
    base.fermer()


def test_etat_des_sources(telegram):
    assert "aucun" in telegram.ecrire("/sources")
    telegram.stockage.noter_reception("leboncoin", telegram.maintenant, True)
    telegram.stockage.noter_courrier(7, 3, telegram.maintenant)
    telegram.stockage.noter_echec_courrier(telegram.maintenant)
    reponse = telegram.ecrire("/sources")
    assert "leboncoin : dernier e-mail le 28/12/2026 à 13:00, 1 lu(s), 0 non compris" in reponse
    assert "en échec" in reponse and "Orpi : aucun e-mail reçu" in reponse


def test_autre_utilisateur_ne_voit_rien(telegram):
    fiche = extraire("Appartement 45 m² Paris 75011 450 000 €")
    numero = enregistrer_alerte(
        telegram.stockage, "leboncoin", "2900000001", fiche, "https://www.leboncoin.fr/ad/2900000001", telegram.maintenant
    )
    reponse = telegram.ecrire("/sources", qui=NOUVEAU)
    assert str(NOUVEAU) in reponse and "leboncoin" not in reponse
    assert "Analyse du bien" not in telegram.ecrire(f"/analyse {numero}", qui=NOUVEAU)
    assert "Analyse du bien" in telegram.ecrire(f"/analyse {numero}", qui=ALICE)


BASE = {"TELEGRAM_JETON": "123456:" + "A" * 35, "ALERTES_ADRESSE": "a@b.fr", "ALERTES_MOT_DE_PASSE": "abcd efgh"}


def test_reglages_des_alertes(tmp_path):
    vide = tmp_path / "absent"
    reglages = lire_reglages({**BASE, "ALERTES_VISIBLES_PAR": "12, 34"}, vide)
    assert reglages.alertes_mot_de_passe == "abcdefgh"
    assert reglages.voit_alertes(34) and not reglages.voit_alertes(56)
    assert "abcd" not in repr(reglages)
    for faux in ({"ALERTES_VISIBLES_PAR": ""}, {"ALERTES_MOT_DE_PASSE": ""}, {"ALERTES_VISIBLES_PAR": "moi"}):
        with pytest.raises(ErreurReglage) as erreur:
            lire_reglages({**BASE, "ALERTES_VISIBLES_PAR": "12", **faux}, vide)
        assert "abcd" not in str(erreur.value)
