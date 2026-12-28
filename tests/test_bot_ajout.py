from conftest import ALICE, BOB

ANNONCE = """2 pièces 38 m² Paris 75011
390 000 €
6e étage sans ascenseur, terrasse.
Camille Exemple 06 00 00 00 00 camille@exemple.fr
https://exemple.fr/ad/42"""


def nombre_de_biens(telegram):
    return telegram.stockage.connexion.execute("SELECT count(*) FROM bien").fetchone()[0]


def coller(telegram, *messages, qui=ALICE):
    telegram.ecrire("/ajouter", qui)
    for message in messages:
        telegram.ecrire(message, qui)
    return telegram.ecrire("/fin", qui)


def test_criteres_saisie_guidee(telegram):
    assert "budget maximum" in telegram.ecrire("/criteres").lower()
    telegram.appuyer("Budget maximum")
    assert "pas compris" in telegram.ecrire("beaucoup").lower()
    telegram.ecrire("400 000")
    assert telegram.stockage.criteres(ALICE) == {}
    texte = telegram.appuyer("Indispensable")
    assert "400 000 €" in texte and "indispensable" in texte
    assert telegram.stockage.criteres(ALICE)["budget maximum"].valeur == "400000"
    assert telegram.stockage.criteres(BOB) == {}


def test_criteres_modifier_puis_effacer(telegram):
    telegram.stockage.definir_critere(ALICE, "pièces", "2", "indispensable")
    telegram.ecrire("/criteres")
    telegram.appuyer("Pièces")
    telegram.ecrire("3")
    telegram.appuyer("Souhaité")
    assert telegram.stockage.criteres(ALICE)["pièces"].niveau == "souhaité"
    telegram.appuyer("Pièces")
    telegram.appuyer("Effacer")
    assert telegram.stockage.criteres(ALICE) == {}


def test_ajout_complet_apres_confirmation(telegram):
    recap = coller(telegram, ANNONCE)
    assert "390 000 €" in recap and "DPE : non précisé" in recap
    assert "Atouts : terrasse" in recap and "6e étage sans ascenseur" in recap
    assert nombre_de_biens(telegram) == 0
    texte = telegram.appuyer("Enregistrer")
    assert "#1 · 11e · 38 m² · 2 pièces" in texte and "Ajoutée à la main" in texte
    assert "https://exemple.fr/ad/42" in texte
    assert nombre_de_biens(telegram) == 1


def test_annonce_en_plusieurs_messages(telegram):
    recap = coller(telegram, "2 pièces 38 m² Paris 75011", "390 000 €", "https://exemple.fr/ad/42")
    assert "11e · 38 m² · 2 pièces" in recap and "390 000 €" in recap


def test_coordonnees_et_texte_non_conserves(telegram):
    coller(telegram, ANNONCE)
    texte = telegram.appuyer("Enregistrer")
    contenu = texte + "\n".join(telegram.stockage.connexion.iterdump())
    for interdit in ("Camille", "06 00", "camille@"):
        assert interdit not in contenu
    assert "Camille" not in repr(dict(telegram.application.user_data))


def test_aucun_apercu_de_lien_demande_a_telegram(telegram):
    coller(telegram, ANNONCE)
    telegram.appuyer("Enregistrer")
    envois = [d for a, d in telegram.envois if a in ("sendMessage", "editMessageText")]
    assert envois and all("is_disabled" in str(d.get("link_preview_options")) for d in envois)


def test_annuler_a_chaque_etape(telegram):
    telegram.ecrire("/ajouter")
    telegram.ecrire(ANNONCE)
    telegram.ecrire("/annuler")
    assert "/ajouter" in telegram.ecrire("/fin")
    coller(telegram, ANNONCE)
    ancien = telegram.boutons()
    telegram.appuyer("Annuler")
    assert "expiré" in telegram.toucher(next(d for t, d in ancien.items() if "Enregistrer" in t))
    assert nombre_de_biens(telegram) == 0


def test_ancien_bouton_ne_confirme_pas_un_nouvel_ajout(telegram):
    coller(telegram, ANNONCE)
    ancien = next(d for t, d in telegram.boutons().items() if "Enregistrer" in t)
    telegram.ecrire("/annuler")
    coller(telegram, ANNONCE)
    assert "expiré" in telegram.toucher(ancien)
    assert nombre_de_biens(telegram) == 0


def test_prix_et_paris_obligatoires(telegram):
    recap = coller(telegram, "Studio de 20 m²")
    assert "prix" in recap and "arrondissement" in recap
    assert not any("Enregistrer" in t for t in telegram.boutons())
    telegram.appuyer("Prix")
    telegram.ecrire("250 000")
    telegram.appuyer("Arrondissement")
    assert "pas compris" in telegram.ecrire("93").lower()
    telegram.ecrire("18e")
    telegram.appuyer("Enregistrer")
    assert nombre_de_biens(telegram) == 1


def test_correction_recalcule_les_points(telegram):
    coller(telegram, ANNONCE)
    telegram.appuyer("Étage")
    recap = telegram.ecrire("4")
    assert "Étage : 4e" in recap and "étage sans ascenseur" not in recap
    telegram.appuyer("Ascenseur")
    assert "Ascenseur : non précisé" in telegram.ecrire("?")
    telegram.appuyer("Atouts et remarques")
    telegram.appuyer("terrasse")
    recap = telegram.appuyer("Terminé")
    assert "terrasse" not in recap
    assert nombre_de_biens(telegram) == 0


def test_fin_sans_texte(telegram):
    assert "coll" in coller(telegram).lower()


def test_criteres_pendant_un_ajout_ne_perd_rien(telegram):
    telegram.ecrire("/ajouter")
    telegram.ecrire(ANNONCE)
    assert "/annuler" in telegram.ecrire("/criteres")
    assert "390 000 €" in telegram.ecrire("/fin")


def test_ajout_hors_criteres_enregistre_et_signale(telegram):
    telegram.stockage.definir_critere(ALICE, "budget maximum", "300000", "indispensable")
    coller(telegram, ANNONCE)
    assert "Hors de tes critères : budget maximum" in telegram.appuyer("Enregistrer")
    assert nombre_de_biens(telegram) == 1


def test_ajout_deja_connu_annonce_et_prive(telegram):
    for qui in (ALICE, ALICE, BOB):
        coller(telegram, ANNONCE, qui=qui)
        texte = telegram.appuyer("Enregistrer", qui)
        assert ("déjà" in texte) == (qui == ALICE and nombre_de_biens(telegram) == 1 and "mis à jour" in texte)
    assert nombre_de_biens(telegram) == 2
