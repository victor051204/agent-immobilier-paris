import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from conftest import ALICE, BOB, NOUVEAU
from telegram.error import Forbidden, NetworkError
from test_bot_recherche import ajouter, budget  # noqa: F401

from agent_immobilier.__main__ import verifier_resumes
from agent_immobilier.biens import Fiche


def regler(telegram, *instant):
    telegram.maintenant = datetime(*instant, tzinfo=UTC)


@pytest.fixture
def actif(telegram, budget):  # noqa: F811
    """Alice a choisi 08:00 (07:00 UTC en hiver) la veille au soir."""
    regler(telegram, 2026, 12, 27, 20)
    telegram.ecrire("/resume 08:00")
    return telegram


def test_inactif_par_defaut(telegram, budget):  # noqa: F811
    ajouter(telegram)
    assert "désactivé" in telegram.ecrire("/resume")
    assert telegram.minute() == []


@pytest.mark.parametrize("saisie, heure", [("08:00", "08:00"), ("8h30", "08:30"), ("19h", "19:00"), ("00:00", "00:00")])
def test_activation(telegram, budget, saisie, heure):  # noqa: F811
    assert heure in telegram.ecrire(f"/resume {saisie}")
    texte = telegram.ecrire("/resume")
    assert heure in texte and "activé" in texte and "désactivé" not in texte


@pytest.mark.parametrize("saisie", ["25:00", "08:60", "demain", "8", "08:00 19:00", "²²:00"])
def test_heure_invalide(actif, saisie):
    assert "/resume 08:00" in actif.ecrire(f"/resume {saisie}")
    assert "08:00" in actif.ecrire("/resume")
    assert actif.stockage.utilisateur(ALICE)["resume_heure"] == "08:00"


def test_annonce_du_prochain_envoi(telegram, budget):  # noqa: F811
    # 13:00 à Paris
    assert "demain" in telegram.ecrire("/resume 08:00")
    assert "aujourd'hui" in telegram.ecrire("/resume 13:05")
    regler(telegram, 2026, 12, 28, 12, 5)
    assert len(telegram.minute()) == 1
    assert "demain" in telegram.ecrire("/resume 19:00")


def test_un_seul_resume_a_l_heure(actif):
    ajouter(actif)
    regler(actif, 2026, 12, 28, 6, 59)
    assert actif.minute() == []
    regler(actif, 2026, 12, 28, 7, 0)
    envois = actif.minute()
    assert {qui for qui, _ in envois} == {ALICE}
    assert "1 nouveauté" in envois[0][1] and "#1" in envois[1][1] and "Nouveau pour toi" in envois[1][1]
    assert actif.releves == 1
    regler(actif, 2026, 12, 28, 7, 1)
    assert actif.minute() == []


def test_heure_deja_passee_pas_d_envoi_avant_demain(telegram, budget):  # noqa: F811
    telegram.ecrire("/resume 08:00")
    assert telegram.minute() == []
    regler(telegram, 2026, 12, 29, 7, 0)
    assert len(telegram.minute()) == 1


def test_lendemain_sans_nouveaute_puis_prix_puis_retour(actif):
    n = ajouter(actif)
    regler(actif, 2026, 12, 28, 7)
    actif.minute()
    regler(actif, 2026, 12, 29, 7)
    ((_, texte),) = actif.minute()
    assert "rien de nouveau" in texte
    actif.stockage.completer_bien(n, Fiche(prix=370000), actif.maintenant)
    regler(actif, 2026, 12, 30, 7)
    assert "prix passé de 390 000 € à 370 000 €" in actif.minute()[1][1]
    regler(actif, 2027, 2, 15, 7)
    actif.stockage.ajouter_annonce("Exemple", str(n), n, None, actif.maintenant)
    assert "retour en vente possible" in actif.minute()[1][1]


def test_suspension_et_reactivation(actif):
    ajouter(actif)
    assert "suspendu" in actif.ecrire("/resume stop")
    regler(actif, 2026, 12, 28, 7)
    assert actif.minute() == []
    assert "#1" in actif.ecrire("/recherche")
    actif.ecrire("/resume 08:00")
    regler(actif, 2026, 12, 29, 7)
    assert len(actif.minute()) == 1


def test_programme_arrete_a_l_heure_envoi_au_redemarrage(actif):
    regler(actif, 2026, 12, 28, 9, 30)
    assert len(actif.minute()) == 1
    assert actif.minute() == []


@pytest.mark.parametrize(
    "avant, apres",
    [
        # Passage à l'heure d'été le 28/03/2027, à l'heure d'hiver le 31/10/2027.
        ((2027, 3, 28, 5, 59), (2027, 3, 28, 6, 0)),
        ((2027, 10, 31, 6, 59), (2027, 10, 31, 7, 0)),
    ],
)
def test_heure_de_paris_malgre_le_changement_d_heure(actif, avant, apres):
    regler(actif, *avant[:3], 0)
    actif.stockage.noter_resume(ALICE, (actif.maintenant - timedelta(days=1)).date())
    regler(actif, *avant)
    assert actif.minute() == []
    regler(actif, *apres)
    assert len(actif.minute()) == 1


@pytest.mark.parametrize("jour", [(2027, 3, 28), (2027, 10, 31)])
def test_heure_inexistante_ou_double_un_seul_envoi(actif, jour):
    regler(actif, *jour[:2], jour[2] - 1, 12)
    actif.ecrire("/resume 02:30")
    total = 0
    for minutes in range(0, 300, 10):
        actif.maintenant = datetime(*jour, tzinfo=UTC) + timedelta(minutes=minutes)
        total += len(actif.minute())
    assert total == 1


def test_criteres_modifies_appliques_au_resume_suivant(actif):
    ajouter(actif)
    actif.stockage.definir_critere(ALICE, "budget maximum", "300000", "indispensable")
    regler(actif, 2026, 12, 28, 7)
    assert "rien de nouveau" in actif.minute()[0][1]


def test_sans_budget(telegram):
    assert "budget maximum" in telegram.ecrire("/resume 13:05")
    regler(telegram, 2026, 12, 28, 12, 5)
    ((_, texte),) = telegram.minute()
    assert "budget maximum" in texte and "/criteres" in texte


def test_toute_personne_abonnee_recoit_son_resume(actif):
    actif.stockage.regler_resume(NOUVEAU, "08:00", actif.maintenant)
    regler(actif, 2026, 12, 28, 7)
    assert {qui for qui, _ in actif.minute()} == {ALICE, NOUVEAU}


def test_source_en_echec_signalee(actif):
    actif.sources_en_echec = ["Exemple"]
    regler(actif, 2026, 12, 28, 7)
    assert "Relevé impossible pour : Exemple" in actif.minute()[0][1]


def test_plus_de_cinq_nouveautes(actif):
    ajouter(actif, 7)
    regler(actif, 2026, 12, 28, 7)
    envois = actif.minute()
    assert "7 nouveautés" in envois[0][1] and "Encore 2 biens" in envois[-1][1]
    assert "#7" in actif.appuyer("Voir la suite")
    regler(actif, 2026, 12, 29, 7)
    assert "rien de nouveau" in actif.minute()[0][1]


@pytest.mark.parametrize("erreur, reprise", [(NetworkError("x"), 1), (Forbidden("bloqué"), 0)])
def test_echec_pour_l_un_sans_effet_sur_l_autre(actif, monkeypatch, erreur, reprise):
    actif.ecrire("/resume 08:00", BOB)
    regler(actif, 2026, 12, 28, 7)
    normal = actif.requete.do_request

    async def en_panne(url, method, request_data=None, **k):
        if request_data and request_data.parameters.get("chat_id") == ALICE:
            raise erreur
        return await normal(url, method, request_data, **k)

    monkeypatch.setattr(actif.requete, "do_request", en_panne)
    assert [qui for qui, _ in actif.minute()] == [BOB]
    monkeypatch.setattr(actif.requete, "do_request", normal)
    assert [qui for qui, _ in actif.minute()] == [ALICE] * reprise


def test_verification_chaque_minute_malgre_une_erreur(monkeypatch):
    pauses, appels = [], []

    async def envoyer():
        appels.append(1)
        if len(appels) == 1:
            raise RuntimeError("panne")

    async def pause(secondes):
        pauses.append(secondes)
        if len(pauses) == 2:
            raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(verifier_resumes(envoyer, pause))
    assert len(appels) == 2 and pauses == [60, 60]
