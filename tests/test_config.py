import logging

import pytest

from agent_immobilier.__main__ import FormatSansSecret
from agent_immobilier.config import ErreurReglage, lire_reglages

BASE = {"TELEGRAM_JETON": "123:SECRET", "TELEGRAM_UTILISATEURS": "1001, 1002"}


def lire(tmp_path, **modifs):
    return lire_reglages({**BASE, **modifs}, tmp_path / ".env")


def test_reglages_valides_sans_boite_email(tmp_path):
    reglages = lire(tmp_path)
    assert reglages.utilisateurs == {1001, 1002}
    assert reglages.seuil_charges == 60


def test_fichier_env_lu_et_environnement_prioritaire(tmp_path):
    (tmp_path / ".env").write_text(
        "# note\nTELEGRAM_JETON='1:fichier'\nTELEGRAM_UTILISATEURS=7\nSEUIL_CHARGES_M2=\n", encoding="utf-8"
    )
    reglages = lire_reglages({"TELEGRAM_UTILISATEURS": "8"}, tmp_path / ".env")
    assert (reglages.jeton, reglages.utilisateurs, reglages.seuil_charges) == ("1:fichier", {8}, 60)


@pytest.mark.parametrize(
    "nom, valeur",
    [
        ("TELEGRAM_JETON", ""),
        ("TELEGRAM_JETON", "SECRET-sans-format"),
        ("TELEGRAM_UTILISATEURS", ""),
        ("TELEGRAM_UTILISATEURS", "1001,SECRET"),
        ("TELEGRAM_UTILISATEURS", "-100"),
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
