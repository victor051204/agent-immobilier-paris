import stat

from agent_immobilier.stockage import Stockage

ALICE, BOB = 1, 2


def test_base_creee_privee_et_conservee(tmp_path):
    chemin = tmp_path / "a" / "b.sqlite3"
    base = Stockage(chemin)
    base.definir_critere(ALICE, "budget maximum", "400000", "indispensable")
    base.fermer()
    assert stat.S_IMODE(chemin.stat().st_mode) == 0o600
    base = Stockage(chemin)
    assert base.criteres(ALICE)["budget maximum"].valeur == "400000"
    base.fermer()


def test_reglages_par_defaut(stockage):
    utilisateur = stockage.utilisateur(ALICE)
    assert (utilisateur["resume_actif"], utilisateur["resume_heure"], utilisateur["dernier_resume"]) == (0, "08:00", None)


def test_un_seul_critere_par_nom(stockage):
    stockage.definir_critere(ALICE, "pièces", "2", "indispensable")
    stockage.definir_critere(ALICE, "pièces", "3", "souhaité")
    criteres = stockage.criteres(ALICE)
    assert [(c.valeur, c.niveau) for c in criteres.values()] == [("3", "souhaité")]


def test_criteres_separes_entre_utilisateurs(stockage):
    stockage.definir_critere(ALICE, "pièces", "2", "indispensable")
    stockage.definir_critere(BOB, "pièces", "4", "souhaité")
    stockage.effacer_critere(ALICE, "pièces")
    assert stockage.criteres(ALICE) == {}
    assert stockage.criteres(BOB)["pièces"].valeur == "4"
