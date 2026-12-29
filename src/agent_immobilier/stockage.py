"""Base SQLite. Ni texte d'annonce ni coordonnées d'annonceur n'y entrent."""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .biens import CHAMPS, Annonce, Bien, Critere
from .config import JOURS_ACTIVE

SCHEMA = """
CREATE TABLE IF NOT EXISTS utilisateur (
    telegram_id INTEGER PRIMARY KEY,
    resume_actif INTEGER NOT NULL DEFAULT 0,
    resume_heure TEXT NOT NULL DEFAULT '08:00',
    dernier_resume TEXT,
    resume_depuis TEXT
);
CREATE TABLE IF NOT EXISTS critere (
    telegram_id INTEGER NOT NULL REFERENCES utilisateur,
    nom TEXT NOT NULL,
    valeur TEXT NOT NULL,
    niveau TEXT NOT NULL CHECK (niveau IN ('indispensable', 'souhaité')),
    PRIMARY KEY (telegram_id, nom)
);
CREATE TABLE IF NOT EXISTS bien (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prix INTEGER CHECK (prix > 0),
    surface REAL CHECK (surface > 0),
    arrondissement INTEGER CHECK (arrondissement BETWEEN 1 AND 20),
    pieces INTEGER,
    etage INTEGER,
    ascenseur INTEGER,
    dpe TEXT,
    charges_annuelles INTEGER,
    mentions TEXT NOT NULL,
    ajoute_par INTEGER,
    retour TEXT
);
CREATE TABLE IF NOT EXISTS annonce (
    source TEXT NOT NULL,
    reference TEXT NOT NULL,
    bien_id INTEGER NOT NULL REFERENCES bien,
    lien TEXT,
    premiere_reception TEXT NOT NULL,
    derniere_reception TEXT NOT NULL,
    PRIMARY KEY (source, reference)
);
CREATE TABLE IF NOT EXISTS prix_observe (
    bien_id INTEGER NOT NULL REFERENCES bien,
    prix INTEGER NOT NULL,
    date TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS presentation (
    telegram_id INTEGER NOT NULL,
    bien_id INTEGER NOT NULL REFERENCES bien,
    prix_presente INTEGER,
    date TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS vente (
    date TEXT NOT NULL,
    prix REAL NOT NULL,
    surface REAL NOT NULL,
    pieces INTEGER,
    arrondissement INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS loyer (
    debut TEXT NOT NULL,
    fin TEXT NOT NULL,
    quartier INTEGER NOT NULL,
    arrondissement INTEGER NOT NULL,
    pieces INTEGER NOT NULL,
    epoque TEXT NOT NULL,
    meuble INTEGER NOT NULL,
    reference REAL NOT NULL,
    majore REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS releve (
    source TEXT PRIMARY KEY,
    reception TEXT NOT NULL,
    lus INTEGER NOT NULL,
    illisibles INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS courrier (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    validite INTEGER NOT NULL DEFAULT 0,
    uid INTEGER NOT NULL DEFAULT 0,
    reussi TEXT,
    echoue TEXT
);
CREATE TABLE IF NOT EXISTS collecte (
    source TEXT PRIMARY KEY,
    nombre INTEGER,
    reussi TEXT,
    echoue TEXT
);
"""

# Colonnes ajoutées après la première version, absentes des bases déjà créées.
AJOUTS = (("utilisateur", "resume_depuis"), ("bien", "retour"))


def _texte(date):
    return date.astimezone(UTC).isoformat()


class Stockage:
    def __init__(self, chemin):
        chemin = Path(chemin)
        chemin.parent.mkdir(parents=True, exist_ok=True)
        os.close(os.open(chemin, os.O_CREAT | os.O_RDWR, 0o600))
        chemin.chmod(0o600)
        self.connexion = sqlite3.connect(chemin, isolation_level=None)
        self.connexion.row_factory = sqlite3.Row
        self.connexion.execute("PRAGMA foreign_keys = ON")
        # Écrase le contenu supprimé, au lieu de le laisser lisible dans le fichier.
        self.connexion.execute("PRAGMA secure_delete = ON")
        self.connexion.executescript(SCHEMA)
        for table, colonne in AJOUTS:
            if colonne not in {x["name"] for x in self.connexion.execute(f"PRAGMA table_info({table})")}:
                self.connexion.execute(f"ALTER TABLE {table} ADD COLUMN {colonne} TEXT")

    def fermer(self):
        self.connexion.close()

    @contextmanager
    def transaction(self):
        """Tout ou rien ; sans effet à l'intérieur d'une transaction déjà ouverte."""
        if self.connexion.in_transaction:
            yield
            return
        self.connexion.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.connexion.execute("ROLLBACK")
            raise
        self.connexion.execute("COMMIT")

    # --- Utilisateurs et critères ---

    def utilisateur(self, uid):
        self.connexion.execute("INSERT OR IGNORE INTO utilisateur (telegram_id) VALUES (?)", (uid,))
        return self.connexion.execute("SELECT * FROM utilisateur WHERE telegram_id = ?", (uid,)).fetchone()

    def criteres(self, uid):
        lignes = self.connexion.execute("SELECT * FROM critere WHERE telegram_id = ? ORDER BY rowid", (uid,))
        return {x["nom"]: Critere(x["valeur"], x["niveau"]) for x in lignes}

    def definir_critere(self, uid, nom, valeur, niveau):
        with self.transaction():
            self.utilisateur(uid)
            self.connexion.execute(
                "INSERT INTO critere VALUES (?, ?, ?, ?) ON CONFLICT (telegram_id, nom) "
                "DO UPDATE SET valeur = excluded.valeur, niveau = excluded.niveau",
                (uid, nom, valeur, niveau),
            )

    def effacer_critere(self, uid, nom):
        self.connexion.execute("DELETE FROM critere WHERE telegram_id = ? AND nom = ?", (uid, nom))

    def effacer_utilisateur(self, uid):
        """Supprime tout ce qui concerne `uid`. Les biens reçus par tous restent."""
        ses_biens = "(SELECT id FROM bien WHERE ajoute_par = :uid)"
        with self.transaction():
            for requete in (
                f"DELETE FROM presentation WHERE telegram_id = :uid OR bien_id IN {ses_biens}",
                f"DELETE FROM annonce WHERE bien_id IN {ses_biens}",
                f"DELETE FROM prix_observe WHERE bien_id IN {ses_biens}",
                "DELETE FROM bien WHERE ajoute_par = :uid",
                "DELETE FROM critere WHERE telegram_id = :uid",
                "DELETE FROM utilisateur WHERE telegram_id = :uid",
            ):
                self.connexion.execute(requete, {"uid": uid})

    def regler_resume(self, uid, heure, date):
        with self.transaction():
            self.utilisateur(uid)
            self.connexion.execute(
                "UPDATE utilisateur SET resume_actif = 1, resume_heure = ?, resume_depuis = ? WHERE telegram_id = ?",
                (heure, _texte(date), uid),
            )

    def abonnes(self):
        """Personnes qui ont demandé un résumé journalier."""
        lignes = self.connexion.execute(
            "SELECT telegram_id FROM utilisateur WHERE resume_actif = 1 ORDER BY telegram_id"
        )
        return [x["telegram_id"] for x in lignes]

    def suspendre_resume(self, uid):
        self.connexion.execute("UPDATE utilisateur SET resume_actif = 0 WHERE telegram_id = ?", (uid,))

    def noter_resume(self, uid, jour):
        self.connexion.execute(
            "UPDATE utilisateur SET dernier_resume = ? WHERE telegram_id = ?", (jour.isoformat(), uid)
        )

    # --- Biens et annonces ---

    def ajouter_bien(self, fiche, ajoute_par, date):
        valeurs = [getattr(fiche, c) for c in CHAMPS]
        with self.transaction():
            numero = self.connexion.execute(
                f"INSERT INTO bien ({', '.join(CHAMPS)}, mentions, ajoute_par) "
                f"VALUES ({', '.join('?' * (len(CHAMPS) + 2))})",
                (*valeurs, json.dumps(sorted(fiche.mentions), ensure_ascii=False), ajoute_par),
            ).lastrowid
            self._observer_prix(numero, fiche.prix, date)
        return numero

    def completer_bien(self, numero, fiche, date):
        """Remplace par les valeurs connues ; une absence n'efface rien."""
        connus = {c: getattr(fiche, c) for c in CHAMPS if getattr(fiche, c) is not None}
        if fiche.mentions:
            connus["mentions"] = json.dumps(sorted(fiche.mentions), ensure_ascii=False)
        with self.transaction():
            if connus:
                self.connexion.execute(
                    f"UPDATE bien SET {', '.join(f'{c} = ?' for c in connus)} WHERE id = ?",
                    (*connus.values(), numero),
                )
            self._observer_prix(numero, fiche.prix, date)

    def _observer_prix(self, numero, prix, date):
        observes = self.prix_observes(numero)
        if prix is not None and (not observes or observes[-1][0] != prix):
            self.connexion.execute("INSERT INTO prix_observe VALUES (?, ?, ?)", (numero, prix, _texte(date)))

    def prix_observes(self, numero):
        lignes = self.connexion.execute("SELECT * FROM prix_observe WHERE bien_id = ? ORDER BY rowid", (numero,))
        return [(x["prix"], datetime.fromisoformat(x["date"])) for x in lignes]

    def ajouter_annonce(self, source, reference, bien_id, lien, date):
        with self.transaction():
            # Vue de nouveau alors que plus aucune annonce du bien n'était active.
            self.connexion.execute(
                "UPDATE bien SET retour = ? WHERE id = ? "
                "AND (SELECT MAX(derniere_reception) FROM annonce WHERE bien_id = bien.id) <= ?",
                (_texte(date), bien_id, _texte(date - timedelta(days=JOURS_ACTIVE))),
            )
            self.connexion.execute(
                "INSERT INTO annonce VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (source, reference) "
                "DO UPDATE SET derniere_reception = excluded.derniere_reception",
                (source, reference, bien_id, lien, _texte(date), _texte(date)),
            )

    def bien_de_l_annonce(self, source, reference):
        ligne = self.connexion.execute(
            "SELECT bien_id FROM annonce WHERE source = ? AND reference = ?", (source, reference)
        ).fetchone()
        return ligne and ligne["bien_id"]

    def biens(self, ajoute_par=None):
        """Tous les biens, ou seulement ceux ajoutés par un utilisateur."""
        annonces = {}
        for x in self.connexion.execute("SELECT * FROM annonce ORDER BY rowid"):
            annonces.setdefault(x["bien_id"], []).append(
                Annonce(
                    x["source"],
                    x["lien"],
                    datetime.fromisoformat(x["premiere_reception"]),
                    datetime.fromisoformat(x["derniere_reception"]),
                )
            )
        resultat = []
        for x in self.connexion.execute("SELECT * FROM bien ORDER BY id"):
            if ajoute_par is None or x["ajoute_par"] == ajoute_par:
                champs = {c: x[c] for c in CHAMPS}
                if champs["ascenseur"] is not None:
                    champs["ascenseur"] = bool(champs["ascenseur"])
                resultat.append(
                    Bien(
                        **champs,
                        mentions=set(json.loads(x["mentions"])),
                        id=x["id"],
                        ajoute_par=x["ajoute_par"],
                        annonces=annonces.get(x["id"], []),
                        retour=x["retour"] and datetime.fromisoformat(x["retour"]),
                    )
                )
        return resultat

    # --- Ce qui a déjà été montré ---

    def noter_presentation(self, uid, bien_id, prix, date):
        self.connexion.execute("INSERT INTO presentation VALUES (?, ?, ?, ?)", (uid, bien_id, prix, _texte(date)))

    # --- Marché ---

    def remplacer_ventes(self, ventes):
        with self.transaction():
            self.connexion.execute("DELETE FROM vente")
            self.connexion.executemany("INSERT INTO vente VALUES (?, ?, ?, ?, ?)", ventes)

    def remplacer_loyers(self, loyers):
        with self.transaction():
            self.connexion.execute("DELETE FROM loyer")
            self.connexion.executemany("INSERT INTO loyer VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", loyers)

    def ventes(self, arrondissement, surface_min, surface_max):
        return self.connexion.execute(
            "SELECT * FROM vente WHERE arrondissement = ? AND surface BETWEEN ? AND ?",
            (arrondissement, surface_min, surface_max),
        ).fetchall()

    def periode_ventes(self):
        """Première et dernière dates de toutes les ventes importées, ou (None, None)."""
        return tuple(self.connexion.execute("SELECT min(date), max(date) FROM vente").fetchone())

    def loyers(self, arrondissement, jour):
        return self.connexion.execute(
            "SELECT * FROM loyer WHERE arrondissement = ? AND ? BETWEEN debut AND fin",
            (arrondissement, jour.isoformat()),
        ).fetchall()

    # --- Alertes e-mail ---

    def etat_courrier(self):
        """`reussi` et `echoue` : dates du dernier relevé réussi, et de l'échec survenu depuis."""
        self.connexion.execute("INSERT OR IGNORE INTO courrier (id) VALUES (1)")
        return dict(self.connexion.execute("SELECT * FROM courrier").fetchone())

    def noter_courrier(self, validite, uid, date):
        self.etat_courrier()
        self.connexion.execute(
            "UPDATE courrier SET validite = ?, uid = ?, reussi = ?, echoue = NULL", (validite, uid, _texte(date))
        )

    def noter_echec_courrier(self, date):
        self.etat_courrier()
        self.connexion.execute("UPDATE courrier SET echoue = ?", (_texte(date),))

    def noter_reception(self, source, date, lisible):
        self.connexion.execute(
            "INSERT INTO releve VALUES (?, ?, ?, ?) ON CONFLICT (source) DO UPDATE SET "
            "reception = excluded.reception, lus = lus + excluded.lus, illisibles = illisibles + excluded.illisibles",
            (source, _texte(date), int(lisible), int(not lisible)),
        )

    def receptions(self):
        return {x["source"]: dict(x) for x in self.connexion.execute("SELECT * FROM releve")}

    # --- Collecte quotidienne ---

    def noter_collecte(self, source, nombre, date):
        self.connexion.execute(
            "INSERT OR REPLACE INTO collecte VALUES (?, ?, ?, NULL)", (source, nombre, _texte(date))
        )

    def noter_echec_collecte(self, source, date):
        self.connexion.execute(
            "INSERT INTO collecte (source, echoue) VALUES (?, ?) "
            "ON CONFLICT (source) DO UPDATE SET echoue = excluded.echoue",
            (source, _texte(date)),
        )

    def collectes(self):
        """Par source : `nombre` et date de la dernière collecte réussie, et `echoue` si un échec l'a suivie."""
        return {
            x["source"]: {
                "nombre": x["nombre"],
                "reussi": x["reussi"] and datetime.fromisoformat(x["reussi"]),
                "echoue": x["echoue"] and datetime.fromisoformat(x["echoue"]),
            }
            for x in self.connexion.execute("SELECT * FROM collecte")
        }

    def derniere_presentation(self, uid, bien_id):
        return self.connexion.execute(
            "SELECT * FROM presentation WHERE telegram_id = ? AND bien_id = ? ORDER BY rowid DESC LIMIT 1",
            (uid, bien_id),
        ).fetchone()
