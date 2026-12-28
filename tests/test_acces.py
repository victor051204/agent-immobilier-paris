import pytest
from conftest import ALICE, INCONNU

GROUPE = {"id": -5, "type": "group", "title": "G"}
MESSAGES = ["/start", "/aide", "/criteres", "/recherche", "/resume", "/ajouter", "/fin", "/annuler", "bonjour"]


@pytest.mark.parametrize("texte", MESSAGES)
def test_inconnu_sans_aucune_reponse(telegram, texte):
    telegram.ecrire(texte, qui=INCONNU)
    assert telegram.envois == []


@pytest.mark.parametrize("texte", MESSAGES)
def test_groupe_sans_aucune_reponse_meme_pour_un_autorise(telegram, texte):
    telegram.ecrire(texte, qui=ALICE, chat=GROUPE)
    assert telegram.envois == []


def test_boutons_ignores_pour_inconnu_et_groupe(telegram):
    telegram.toucher("critere:0", qui=INCONNU)
    telegram.toucher("critere:0", qui=ALICE, chat=GROUPE)
    assert telegram.envois == []


def test_message_modifie_ignore(telegram):
    telegram.ecrire("/start", genre="edited_message")
    assert telegram.envois == []


def test_autorise_recoit_l_aide_des_commandes_disponibles(telegram):
    texte = telegram.ecrire("/start")
    assert all(c in texte for c in ("/criteres", "/recherche", "/resume", "/ajouter"))
    assert "/analyse" not in texte
    assert telegram.ecrire("/aide") == texte
