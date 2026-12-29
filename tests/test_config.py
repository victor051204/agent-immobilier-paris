import logging

import pytest

from agent_immobilier.__main__ import FormatSansSecret
from agent_immobilier.config import ErreurReglage, lire_reglages

BASE = {"TELEGRAM_JETON": "123:SECRET"}


def lire(tmp_path, **modifs):
    return lire_reglages({**BASE, **modifs}, tmp_path / ".env")


def test_reglages_valides_sans_boite_email(tmp_path):
    assert lire(tmp_path).seuil_charges == 60


def test_ancienne_liste_d_utilisateurs_ignoree(tmp_path):
    assert lire(tmp_path, TELEGRAM_UTILISATEURS="1001,x") == lire(tmp_path)


def test_fichier_env_lu_et_environnement_prioritaire(tmp_path):
    (tmp_path / ".env").write_text(
        "# note\nTELEGRAM_JETON='1:fichier'\nSEUIL_CHARGES_M2=70\n", encoding="utf-8"
    )
    reglages = lire_reglages({"SEUIL_CHARGES_M2": "80"}, tmp_path / ".env")
    assert (reglages.jeton, reglages.seuil_charges) == ("1:fichier", 80)


@pytest.mark.parametrize(
    "nom, valeur",
    [
        ("TELEGRAM_JETON", ""),
        ("TELEGRAM_JETON", "SECRET-sans-format"),
        ("SEUIL_CHARGES_M2", "SECRET"),
        ("SEUIL_CHARGES_M2", "0"),
        ("SEUIL_CHARGES_M2", "nan"),
    ],
)
def test_reglage_invalide_nomme_sans_montrer_sa_valeur(tmp_path, nom, valeur):
    with pytest.raises(ErreurReglage) as erreur:
        lire(tmp_path, **{nom: valeur})
    assert nom in str(erreur.value)
    assert "SECRET" not in str(erreur.value)


def test_jeton_absent_de_l_affichage_et_du_journal(tmp_path):
    reglages = lire(tmp_path)
    assert "SECRET" not in repr(reglages)
    ligne = logging.LogRecord("x", logging.ERROR, "", 0, "refus de %s", ("123:SECRET",), None)
    assert "SECRET" not in FormatSansSecret(reglages.jeton).format(ligne)
