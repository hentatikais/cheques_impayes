"""
core/database.py — SQLite embarqué optimisé
Modèle correct : 1 DOSSIER = 1 DÉBITEUR + N CHÈQUES
"""
from __future__ import annotations
import sqlite3, shutil, threading, logging
from datetime import date, datetime
from pathlib import Path

from core.paths import data_dir

log = logging.getLogger(__name__)

_APP_DIR = data_dir()
DB_PATH  = _APP_DIR / "cheques.db"
BAK_DIR  = _APP_DIR / "backups"
_local   = threading.local()

# ═════════════════════════════════════════════════════════════════════════════
SCHEMA = """
PRAGMA journal_mode   = WAL;
PRAGMA synchronous    = NORMAL;
PRAGMA foreign_keys   = ON;
PRAGMA temp_store     = MEMORY;
PRAGMA cache_size     = -8000;

-- ── Boîtes d'archive ─────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS boites_archive (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT UNIQUE NOT NULL,
    label       TEXT NOT NULL DEFAULT '',
    periode     TEXT DEFAULT '',
    capacite    INTEGER DEFAULT 200,
    emplacement TEXT DEFAULT '',
    couleur     TEXT DEFAULT '#1D9E75',
    created_at  TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now'))
);

-- ── Débiteurs ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS debiteurs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    raison_sociale   TEXT NOT NULL,
    type_personne    TEXT DEFAULT 'physique',
    matricule_fiscal TEXT DEFAULT '',
    cin              TEXT DEFAULT '',
    gerant           TEXT DEFAULT '',
    telephone        TEXT DEFAULT '',
    telephone2       TEXT DEFAULT '',
    email            TEXT DEFAULT '',
    adresse          TEXT DEFAULT '',
    gouvernorat      TEXT DEFAULT '',
    banque           TEXT DEFAULT '',    -- banque principale
    agence_bancaire  TEXT DEFAULT '',
    secteur          TEXT DEFAULT '',
    risque           TEXT DEFAULT 'faible',
    notes            TEXT DEFAULT '',
    created_at       TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now')),
    updated_at       TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_deb_rs  ON debiteurs(raison_sociale);
CREATE INDEX IF NOT EXISTS idx_deb_tel ON debiteurs(telephone);

-- ── Sociétés émettrices (chèques / attestations) ─────────────────────────
CREATE TABLE IF NOT EXISTS societes (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    type_personne        TEXT DEFAULT 'morale',
    nom                  TEXT UNIQUE NOT NULL,
    matricule_fiscal     TEXT DEFAULT '',
    entete_fr_titre      TEXT DEFAULT '',
    entete_fr_sous_titre TEXT DEFAULT '',
    entete_fr_details    TEXT DEFAULT '',
    ville_fr             TEXT DEFAULT 'Tunis',
    pied_fr              TEXT DEFAULT '',
    entete_ar_titre      TEXT DEFAULT '',
    entete_ar_sous_titre TEXT DEFAULT '',
    entete_ar_details    TEXT DEFAULT '',
    ville_ar             TEXT DEFAULT 'تونس',
    pied_ar              TEXT DEFAULT '',
    gerant_fr            TEXT DEFAULT '',
    gerant_ar            TEXT DEFAULT '',
    gerant_cin           TEXT DEFAULT '',
    gerant_cin_date      TEXT DEFAULT '',
    logo_path            TEXT DEFAULT '',
    est_defaut           INTEGER DEFAULT 0,
    actif                INTEGER DEFAULT 1,
    created_at           TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now'))
);

-- ── DOSSIERS (1 par débiteur) ─────────────────────────────────────────────
-- Le dossier représente la relation commerciale avec un débiteur.
-- Il agrège N chèques impayés.
CREATE TABLE IF NOT EXISTS dossiers (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    numero_dossier       TEXT UNIQUE NOT NULL,   -- ex: 1070.257, CI-2024-0001
    prefix               TEXT DEFAULT 'CI',
    debiteur_id          INTEGER NOT NULL REFERENCES debiteurs(id),
    boite_id             INTEGER REFERENCES boites_archive(id),
    societe_id           INTEGER REFERENCES societes(id),  -- société ayant versé le chèque / émettant l'attestation

    -- Certificat / attestation de paiement (par dossier)
    certificat_paiement      INTEGER DEFAULT 0,   -- 0=non délivré, 1=délivré
    certificat_paiement_date TEXT DEFAULT '',
    certificat_paiement_ref  TEXT DEFAULT '',

    -- Statut global du dossier
    statut               TEXT DEFAULT 'impaye',
    -- impaye / relance1 / mdm / recouvrement / judiciaire / amiable / regle / irrecouvrables
    sous_statut          TEXT DEFAULT '',
    priorite_score       INTEGER DEFAULT 0,
    next_action_date     TEXT DEFAULT '',
    next_action_type     TEXT DEFAULT '',

    -- SRC / Judiciaire
    src_nom              TEXT DEFAULT '',
    src_ref              TEXT DEFAULT '',
    src_commission_pct   REAL DEFAULT 0,
    src_date_mandat      TEXT DEFAULT '',
    ref_bordereau        TEXT DEFAULT '',
    avocat_nom           TEXT DEFAULT '',
    tribunal             TEXT DEFAULT '',
    ref_judiciaire       TEXT DEFAULT '',
    date_injonction      TEXT DEFAULT '',

    -- Accord amiable
    accord_montant       REAL DEFAULT 0,
    accord_date          TEXT DEFAULT '',
    accord_rabais_pct    REAL DEFAULT 0,

    -- Irrecouvrabilité
    irr_motif            TEXT DEFAULT '',
    irr_date             TEXT DEFAULT '',
    irr_pieces           TEXT DEFAULT '',

    -- Archive physique
    chemise              TEXT DEFAULT '',
    emplacement_physique TEXT DEFAULT '',

    -- Plainte pénale
    plainte_penale       INTEGER DEFAULT 0,
    plainte_date         TEXT DEFAULT '',
    plainte_ref          TEXT DEFAULT '',

    -- Méta
    taux_interet         REAL DEFAULT 8.0,   -- taux légal applicable au dossier
    agent_responsable    TEXT DEFAULT '',
    notes_internes       TEXT DEFAULT '',
    source_feuille       TEXT DEFAULT '',    -- feuille Excel d'origine
    created_at           TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now')),
    updated_at           TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_dos_num    ON dossiers(numero_dossier);
CREATE INDEX IF NOT EXISTS idx_dos_stat   ON dossiers(statut);
CREATE INDEX IF NOT EXISTS idx_dos_score  ON dossiers(priorite_score DESC);
CREATE INDEX IF NOT EXISTS idx_dos_deb    ON dossiers(debiteur_id);
CREATE INDEX IF NOT EXISTS idx_dos_boite  ON dossiers(boite_id);
CREATE INDEX IF NOT EXISTS idx_dos_ref    ON dossiers(ref_bordereau);

-- ── CHÈQUES (N par dossier) ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS cheques (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    dossier_id        INTEGER NOT NULL REFERENCES dossiers(id) ON DELETE CASCADE,
    numero_cheque     TEXT DEFAULT '',
    banque            TEXT DEFAULT '',
    montant           REAL NOT NULL DEFAULT 0,
    date_cheque       TEXT NOT NULL DEFAULT '',   -- date d'émission / de retour
    -- Type d'effet et mentions légales tunisiennes (chèque / traite)
    type_effet        TEXT DEFAULT 'cheque',      -- 'cheque' / 'traite'
    date_presentation TEXT DEFAULT '',            -- chèque : date présentation banque (art. 391 C.com)
    date_echeance     TEXT DEFAULT '',            -- traite : date d'échéance (art. 311 & 335 C.com)
    acceptee          INTEGER DEFAULT 1,          -- traite : acceptée par le tiré (3 ans vs 1 an)
    avaliseur         TEXT DEFAULT '',            -- traite : nom / CIN de l'avaliseur
    sans_protet       INTEGER DEFAULT 0,          -- traite : clause retour sans frais / sans protêt
    protet_recu       INTEGER DEFAULT 0,          -- traite : protêt dressé par huissier-notaire
    protet_date       TEXT DEFAULT '',            -- traite : date du protêt
    huissier_nom      TEXT DEFAULT '',            -- traite : huissier-notaire
    frais_protet      REAL DEFAULT 0,             -- traite : frais de protêt / huissier récupérables (art. 311 C.com)
    injonction_statut TEXT DEFAULT '',            -- traite : mise_en_demeure / requete / ordonnance / signifiee / opposition / execution
    injonction_ref    TEXT DEFAULT '',            -- traite : N° affaire / ordonnance injonction de payer (art. 59 CPCC)
    injonction_date   TEXT DEFAULT '',            -- traite : date du jalon d'injonction
    rib_tire          TEXT DEFAULT '',            -- traite : RIB / domiciliation du tiré
    motif_refus       TEXT DEFAULT '',
    attestation       INTEGER DEFAULT 0,          -- 0=non 1=oui
    statut_cheque     TEXT DEFAULT 'impaye',      -- impaye / regle / partiellement / irrecouvrables
    montant_rembourse REAL DEFAULT 0,             -- somme effectivement payée sur ce chèque
    remise_principal  REAL DEFAULT 0,             -- rabais accordé sur capital
    date_remboursement TEXT DEFAULT '',           -- date d'encaissement
    -- SRC : Société de Recouvrement
    is_src            INTEGER DEFAULT 0,          -- 0=interne, 1=envoyé SRC
    src_nom           TEXT DEFAULT '',            -- Nom de la société de recouvrement
    date_envoi_src    TEXT DEFAULT '',            -- Date d'envoi
    -- Emplacement physique du titre
    emplacement_physique TEXT DEFAULT 'Bureau',    -- Bureau / Magasin / Chauffeur / SRC / Client
    date_emplacement     TEXT DEFAULT '',
    -- Société émettrice (ayant versé le chèque / émettant l'attestation)
    societe_id        INTEGER REFERENCES societes(id),
    -- Certificat / attestation de paiement (par chèque)
    certificat_paiement      INTEGER DEFAULT 0,   -- 0=non délivré, 1=délivré
    certificat_paiement_date TEXT DEFAULT '',
    certificat_paiement_ref  TEXT DEFAULT '',
    -- ARP : Attestation de Reconstitution de Provision
    arp_recue         INTEGER DEFAULT 0,          -- 0=non 1=oui
    arp_date          TEXT DEFAULT '',            -- date de réception de l'ARP
    arp_ref           TEXT DEFAULT '',            -- référence bancaire ARP
    notes             TEXT DEFAULT '',
    created_at        TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_chq_dos ON cheques(dossier_id);
CREATE INDEX IF NOT EXISTS idx_chq_src ON cheques(is_src);
CREATE INDEX IF NOT EXISTS idx_chq_num ON cheques(numero_cheque);
CREATE INDEX IF NOT EXISTS idx_chq_soc ON cheques(societe_id);
CREATE INDEX IF NOT EXISTS idx_chq_type ON cheques(type_effet);

-- ── Paiements (liés à un ou plusieurs chèques) ────────────────────────────
-- Un paiement peut solder un ou plusieurs chèques en une seule opération.
CREATE TABLE IF NOT EXISTS paiements (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    dossier_id        INTEGER NOT NULL REFERENCES dossiers(id) ON DELETE CASCADE,
    date_paiement     TEXT NOT NULL DEFAULT (date('now')),
    montant_verse     REAL NOT NULL DEFAULT 0,    -- montant réellement encaissé
    remise_interets   REAL DEFAULT 0,             -- intérêts remis/annulés
    remise_principal  REAL DEFAULT 0,             -- rabais sur capital accordé
    mode_paiement     TEXT DEFAULT '',
    ref_paiement      TEXT DEFAULT '',
    cheques_soldes    TEXT DEFAULT '',            -- IDs des chèques soldés (JSON: [1,2,3])
    agent_nom         TEXT DEFAULT '',            -- Agent ayant encaissé
    is_remis_caisse   INTEGER DEFAULT 0,          -- 0=non, 1=oui
    date_remise_caisse TEXT DEFAULT '',           -- Date de remise en caisse/banque
    frais_src         REAL DEFAULT 0,             -- Frais déduits par la SRC
    notes             TEXT DEFAULT '',
    solder_dossier    INTEGER DEFAULT 0,          -- 1 si passage statut regle
    created_at        TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_pay_dos ON paiements(dossier_id);
CREATE INDEX IF NOT EXISTS idx_pay_date ON paiements(date_paiement);
CREATE INDEX IF NOT EXISTS idx_pay_agent ON paiements(agent_nom);

-- ── Remises en caisse (Versement agents -> Société) ──────────────────────
CREATE TABLE IF NOT EXISTS remises_caisse (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_nom       TEXT NOT NULL,
    date_remise     TEXT NOT NULL DEFAULT (date('now')),
    montant_total   REAL NOT NULL,
    nb_paiements    INTEGER DEFAULT 0,
    paiements_ids   TEXT,           -- JSON list of payment IDs
    notes           TEXT DEFAULT '',
    created_at      TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now'))
);

-- ── Actions / Historique relances ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS actions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    dossier_id  INTEGER NOT NULL REFERENCES dossiers(id) ON DELETE CASCADE,
    type_action TEXT NOT NULL,
    date_action TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now')),
    agent       TEXT DEFAULT '',
    resultat    TEXT DEFAULT '',
    montant     REAL DEFAULT 0,
    notes       TEXT DEFAULT '',
    created_at  TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_act_dos  ON actions(dossier_id);
CREATE INDEX IF NOT EXISTS idx_act_date ON actions(date_action);

-- ── Échéances de paiement ─────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS echeances (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    dossier_id     INTEGER NOT NULL REFERENCES dossiers(id) ON DELETE CASCADE,
    numero_verse   INTEGER NOT NULL,
    montant_du     REAL NOT NULL,
    date_echeance  TEXT NOT NULL,
    date_paiement  TEXT DEFAULT '',
    montant_paye   REAL DEFAULT 0,
    statut         TEXT DEFAULT 'attente',
    mode_paiement  TEXT DEFAULT '',
    ref_paiement   TEXT DEFAULT '',
    notes          TEXT DEFAULT '',
    created_at     TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_ech_dos  ON echeances(dossier_id);
CREATE INDEX IF NOT EXISTS idx_ech_date ON echeances(date_echeance);

-- ── Historique des numéros de dossier ───────────────────────────────────
-- Conserve TOUS les numéros successifs d'un dossier :
--   interne (BOITE1-005), SRC (1070.257), judiciaire (ref tribunal), etc.
CREATE TABLE IF NOT EXISTS historique_numeros (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    dossier_id  INTEGER NOT NULL REFERENCES dossiers(id) ON DELETE CASCADE,
    numero      TEXT NOT NULL,
    type_numero TEXT NOT NULL DEFAULT 'interne',
    -- interne / src / judiciaire / irrecouvrables / ancien
    date_affectation TEXT DEFAULT (date('now')),
    source      TEXT DEFAULT '',   -- feuille Excel, bordereau, etc.
    notes       TEXT DEFAULT '',
    created_at  TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_hnum_dos ON historique_numeros(dossier_id);
CREATE INDEX IF NOT EXISTS idx_hnum_num ON historique_numeros(numero);

-- ── Emplacements physiques ────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS emplacements (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nom         TEXT UNIQUE NOT NULL,
    actif       INTEGER DEFAULT 1,
    created_at  TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now'))
);
INSERT OR IGNORE INTO emplacements (nom) VALUES ('Bureau'), ('Magasin'), ('Chauffeur'), ('SRC'), ('Client'), ('Sortie — Signature certificat');

-- ── Agents ────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS agents (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nom         TEXT UNIQUE NOT NULL,
    password    TEXT DEFAULT '',
    role        TEXT DEFAULT 'agent', -- admin / agent
    actif       INTEGER DEFAULT 1,
    created_at  TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now'))
);

-- ── Journal d'audit ───────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now')),
    agent_nom   TEXT DEFAULT '',
    action      TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id   INTEGER,
    details     TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_audit_date ON audit_log(created_at);
CREATE INDEX IF NOT EXISTS idx_audit_act  ON audit_log(action);

-- ── Inventaire physique des chèques ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS inventaires (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nom          TEXT NOT NULL,
    scope_type   TEXT NOT NULL DEFAULT 'emplacement',  -- 'emplacement' | 'boite' | 'tous'
    scope_valeur TEXT DEFAULT '',
    statut       TEXT NOT NULL DEFAULT 'en_cours',     -- 'en_cours' | 'cloture'
    agent_nom    TEXT DEFAULT '',
    date_debut   TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now')),
    date_fin     TEXT DEFAULT '',
    notes        TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS inventaire_lignes (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    inventaire_id       INTEGER NOT NULL REFERENCES inventaires(id) ON DELETE CASCADE,
    cheque_id           INTEGER REFERENCES cheques(id) ON DELETE SET NULL,
    numero_scanne       TEXT NOT NULL,
    statut_ligne        TEXT NOT NULL DEFAULT 'attendu', -- 'attendu' | 'present' | 'mal_classe' | 'inconnu'
    emplacement_attendu TEXT DEFAULT '',
    emplacement_trouve  TEXT DEFAULT '',
    scanned_at          TEXT DEFAULT '',
    notes               TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_invl_inv ON inventaire_lignes(inventaire_id);
CREATE INDEX IF NOT EXISTS idx_invl_chq ON inventaire_lignes(cheque_id);
CREATE INDEX IF NOT EXISTS idx_invl_num ON inventaire_lignes(numero_scanne);

-- ── Mouvements physiques des chèques (sorties signature certificat / prêts) ─
CREATE TABLE IF NOT EXISTS mouvements_cheques (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    cheque_id           INTEGER NOT NULL REFERENCES cheques(id) ON DELETE CASCADE,
    dossier_id          INTEGER NOT NULL REFERENCES dossiers(id) ON DELETE CASCADE,
    type_mouvement      TEXT NOT NULL DEFAULT 'sortie_signature',
    emplacement_depart  TEXT DEFAULT '',
    emplacement_arrivee TEXT DEFAULT '',
    porteur             TEXT DEFAULT '',
    motif               TEXT DEFAULT '',
    agent_nom           TEXT DEFAULT '',
    date_sortie         TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S','now')),
    date_retour         TEXT DEFAULT '',
    statut              TEXT NOT NULL DEFAULT 'en_cours', -- 'en_cours' | 'retourne'
    notes               TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_mvt_chq ON mouvements_cheques(cheque_id);
CREATE INDEX IF NOT EXISTS idx_mvt_st  ON mouvements_cheques(statut);
INSERT OR IGNORE INTO agents (nom, role, password) VALUES ('Admin', 'admin', 'admin123');
INSERT OR IGNORE INTO agents (nom, role) VALUES ('Agent Principal', 'agent');

-- ── Paramètres ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS parametres (
    cle    TEXT PRIMARY KEY,
    valeur TEXT DEFAULT '',
    label  TEXT DEFAULT ''
);
INSERT OR IGNORE INTO parametres VALUES
  ('taux_interet_legal',    '8.00',   'Taux intérêt légal BCT (%)'),
  ('frais_bancaires_defaut','10.000', 'Frais retour bancaire / chèque (DT)'),
  ('delai_relance1',        '3',      'Délai 1ère relance (jours)'),
  ('delai_mdm1',            '15',     'Délai 1ère MDM (jours)'),
  ('delai_mdm2',            '30',     'Délai 2ème MDM (jours)'),
  ('delai_src',             '45',     'Délai passage SRC (jours)'),
  ('delai_judiciaire',      '90',     'Délai judiciaire (jours)'),
  ('delai_regularisation_bancaire', '7', 'Délai bancaire régularisation (j ouvrables — Loi 2024-41)'),
  ('delai_conciliation_mois', '9',      'Durée max conciliation / échelonnement (mois — Loi 2024-41)'),
  ('seuil_penal_cheque',    '5000',   'Seuil pénal chèque sans provision (DT — Loi 2024-41)'),
  ('plafond_cheque_dt',     '30000',  'Plafond légal nouveau chèque (DT — Loi 2024-41)'),
  ('date_entree_loi_2024',  '2025-02-02', 'Date entrée en vigueur Loi n° 2024-41'),
  ('w_montant',             '25',     'Poids algo: montant total'),
  ('w_anciennete',          '20',     'Poids algo: ancienneté'),
  ('w_prescription',        '15',     'Poids algo: prescription'),
  ('w_relance',             '10',     'Poids algo: délai relance'),
  ('w_interets',            '8',      'Poids algo: intérêts'),
  ('w_reactivite',          '8',      'Poids algo: réactivité'),
  ('w_frais',               '5',      'Poids algo: nb chèques'),
  ('w_incidents',           '5',      'Poids algo: incidents'),
  ('w_rupture',             '4',      'Poids algo: accord rompu'),
  ('raison_sociale_societe','Meubles cinq etoiles', 'Raison sociale société'),
  ('matricule_fiscal',      '0925722W', 'Matricule fiscal'),
  ('prefix_dossier_defaut', 'CI',     'Préfixe dossier par défaut'),
  ('sauvegarde_auto',       '1',      'Sauvegarde automatique'),
  ('db_version',            '4',      'Version schéma');
"""

# ── Triggers ──────────────────────────────────────────────────────────────
TRIGGERS = """
CREATE TRIGGER IF NOT EXISTS trg_dossiers_updated
    AFTER UPDATE ON dossiers
BEGIN
    UPDATE dossiers SET updated_at=strftime('%Y-%m-%dT%H:%M:%S','now')
    WHERE id=NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_debiteurs_updated
    AFTER UPDATE ON debiteurs
BEGIN
    UPDATE debiteurs SET updated_at=strftime('%Y-%m-%dT%H:%M:%S','now')
    WHERE id=NEW.id;
END;
"""

# ── Vues calculées ────────────────────────────────────────────────────────
VIEWS = """
-- Vue principale des dossiers avec agrégats chèques
CREATE VIEW IF NOT EXISTS v_dossiers AS
SELECT
    d.*,
    de.raison_sociale,
    de.telephone,
    de.telephone2,
    de.email,
    de.risque,
    de.matricule_fiscal,
    de.cin,
    de.gerant,
    de.banque        AS banque_principale,
    GROUP_CONCAT(DISTINCT sc.nom) AS societes_cheques,
    ba.code          AS boite_code,
    ba.label         AS boite_label,
    ba.emplacement   AS boite_emplacement,

    -- Agrégats chèques (tous les chèques)
    COUNT(c.id)                        AS nb_cheques,
    ROUND(SUM(c.montant), 3)           AS montant_total,
    ROUND(SUM(CASE WHEN c.statut_cheque='regle' THEN c.montant ELSE 0 END), 3) AS montant_rembourse_total,
    COUNT(CASE WHEN c.statut_cheque='regle' THEN 1 END)    AS nb_cheques_regles,
    COUNT(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN 1 END) AS nb_cheques_impaye,
    COUNT(CASE WHEN c.statut_cheque='irrecouvrables' THEN 1 END) AS nb_cheques_irrecouvrables,
    COUNT(CASE WHEN c.arp_recue=1 AND c.statut_cheque NOT IN ('regle','irrecouvrables') THEN 1 END) AS nb_arp_recues,
    COUNT(CASE WHEN COALESCE(c.certificat_paiement,0)=1 THEN 1 END) AS nb_certificats_paiement,
    COUNT(CASE WHEN COALESCE(c.type_effet,'cheque')='traite' THEN 1 END) AS nb_traites,
    COUNT(CASE WHEN COALESCE(c.type_effet,'cheque')='cheque' AND c.statut_cheque NOT IN ('regle','irrecouvrables') AND c.montant <= 5000 THEN 1 END) AS nb_cheques_civils,
    COUNT(CASE WHEN COALESCE(c.type_effet,'cheque')='cheque' AND c.montant > 30000 AND c.date_cheque >= '2025-02-02' THEN 1 END) AS nb_cheques_plafond_depasse,
    GROUP_CONCAT(DISTINCT COALESCE(c.type_effet,'cheque')) AS types_effets,
    -- Capital restant dû (chèques actifs uniquement, hors réglés et irrécouvrables — aligné sur v_stats)
    ROUND(SUM(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN
        MAX(0, c.montant - COALESCE(c.montant_rembourse, 0) - COALESCE(c.remise_principal, 0))
        ELSE 0 END), 3)                AS capital_restant,
    MIN(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN c.date_cheque ELSE NULL END)
        AS date_premier_cheque,
    MAX(c.date_cheque)                 AS date_dernier_cheque,
    MIN(c.montant)                     AS montant_min_cheque,
    MAX(c.montant)                     AS montant_max_cheque,
    GROUP_CONCAT(DISTINCT c.banque)    AS banques,
    GROUP_CONCAT(DISTINCT c.emplacement_physique) AS emplacements,

    -- Paiements déjà reçus
    COALESCE((SELECT ROUND(SUM(p.montant_verse),3) FROM paiements p WHERE p.dossier_id=d.id), 0)
        AS total_verse,
    COALESCE((SELECT ROUND(SUM(p.remise_interets),3) FROM paiements p WHERE p.dossier_id=d.id), 0)
        AS total_remise_interets,
    COALESCE((SELECT ROUND(SUM(p.remise_principal),3) FROM paiements p WHERE p.dossier_id=d.id), 0)
        AS total_remise_principal,

    -- Ancienneté basée sur le premier titre actif impayé (échéance pour traite, présentation/émission pour chèque)
    CAST(julianday('now') - julianday(
        MIN(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN
            CASE
                WHEN COALESCE(c.type_effet,'cheque')='traite' AND COALESCE(c.date_echeance,'')!='' THEN c.date_echeance
                WHEN COALESCE(c.date_presentation,'')!='' THEN c.date_presentation
                ELSE c.date_cheque
            END
        ELSE NULL END)
    ) AS INTEGER)  AS anciennete_jours,
    -- Prescription légale tunisienne (min restant parmi les titres actifs impayés) :
    --   Chèque déjà versé & retourné impayé (attestation=1 ou date_presentation renseignée) :
    --     • ≤ 5 000 DT post-02/02/2025 (Loi 2024-41, civil) : 15 ans (5475 j — art. 402 COC)
    --     • > 5 000 DT ou antérieur au 02/02/2025 (pénal)   : 3 ans (1095 j — art. 5 CPP)
    --   Chèque non encore versé : 6 mois (180 j — art. 398 C.com) après +8 j
    --   Traite acceptée (art. 335 C.com) : 3 ans (1095 j) après échéance
    --   Traite non acceptée (art. 335 C.com) : 1 an (365 j) après protêt ou échéance
    COALESCE(MIN(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN
        MAX(0,
            (CASE
                WHEN COALESCE(c.type_effet,'cheque')='traite' AND COALESCE(c.acceptee,1)=1 THEN 1095
                WHEN COALESCE(c.type_effet,'cheque')='traite' THEN 365
                WHEN (COALESCE(c.attestation,0)=1 OR COALESCE(c.date_presentation,'')!='')
                     AND c.montant <= 5000 THEN 5475
                WHEN (COALESCE(c.attestation,0)=1 OR COALESCE(c.date_presentation,'')!='') THEN 1095
                ELSE 180
            END)
            - CAST(julianday('now') - julianday(
                CASE
                    WHEN COALESCE(c.type_effet,'cheque')='traite' AND COALESCE(c.acceptee,1)=0 AND COALESCE(c.protet_date,'')!='' THEN c.protet_date
                    WHEN COALESCE(c.type_effet,'cheque')='traite' AND COALESCE(c.date_echeance,'')!='' THEN c.date_echeance
                    WHEN COALESCE(c.type_effet,'cheque')='cheque' AND COALESCE(c.date_presentation,'')!='' THEN c.date_presentation
                    WHEN COALESCE(c.type_effet,'cheque')='cheque' AND COALESCE(c.attestation,0)=1 THEN c.date_cheque
                    WHEN COALESCE(c.type_effet,'cheque')='cheque' THEN date(c.date_cheque, '+8 days')
                    ELSE c.date_cheque
                END
            ) AS INTEGER)
        )
    ELSE NULL END), 0) AS jours_avant_prescription,

    -- Intérêts calculés TITRE PAR TITRE (aligné sur v_stats — hors réglés et irrécouvrables)
    ROUND(SUM(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN
        MAX(0, c.montant - COALESCE(c.montant_rembourse, 0) - COALESCE(c.remise_principal, 0))
        * COALESCE(d.taux_interet, 8.0) / 100.0
        * (MAX(0, CAST(julianday('now') - julianday(
            CASE
                WHEN COALESCE(c.type_effet,'cheque')='traite' AND COALESCE(c.date_echeance,'')!='' THEN c.date_echeance
                WHEN COALESCE(c.date_presentation,'')!='' THEN c.date_presentation
                ELSE c.date_cheque
            END
          ) AS REAL)) / 365.0)
        ELSE 0 END),
    3) AS interets_courus,

    -- Frais de protêt / huissier récupérables sur traites actives (art. 311 C.com)
    ROUND(SUM(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables')
              THEN COALESCE(c.frais_protet, 0) ELSE 0 END), 3) AS total_frais_protet,

    -- Total créance restante = capital restant + intérêts (titre par titre) + frais bancaires + frais protêt (aligné sur v_stats)
    ROUND(
        SUM(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN
            MAX(0, c.montant - COALESCE(c.montant_rembourse, 0) - COALESCE(c.remise_principal, 0)) ELSE 0 END)
        + SUM(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN
            MAX(0, c.montant - COALESCE(c.montant_rembourse, 0) - COALESCE(c.remise_principal, 0))
            * COALESCE(d.taux_interet, 8.0) / 100.0
            * (MAX(0, CAST(julianday('now') - julianday(
                CASE
                    WHEN COALESCE(c.type_effet,'cheque')='traite' AND COALESCE(c.date_echeance,'')!='' THEN c.date_echeance
                    WHEN COALESCE(c.date_presentation,'')!='' THEN c.date_presentation
                    ELSE c.date_cheque
                END
              ) AS REAL)) / 365.0)
            ELSE 0 END)
        + COUNT(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN 1 END) * CAST(COALESCE((SELECT valeur FROM parametres WHERE cle='frais_bancaires_defaut'), '10.0') AS REAL)
        + SUM(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN COALESCE(c.frais_protet, 0) ELSE 0 END),
    3) AS total_creance,

    -- Dernière action
    (SELECT MAX(date_action) FROM actions a WHERE a.dossier_id=d.id)
        AS derniere_action,

    -- Rupture accord
    CASE WHEN EXISTS(
        SELECT 1 FROM echeances e
        WHERE e.dossier_id=d.id AND e.statut='attente'
          AND e.date_echeance < date('now')
    ) THEN 1 ELSE 0 END AS rupture_accord

FROM dossiers d
JOIN  debiteurs      de ON d.debiteur_id=de.id
LEFT JOIN cheques    c  ON c.dossier_id=d.id
LEFT JOIN boites_archive ba ON d.boite_id=ba.id
LEFT JOIN societes   sc ON c.societe_id=sc.id
GROUP BY d.id;

-- Vue stats dashboard
CREATE VIEW IF NOT EXISTS v_stats AS
SELECT
    COUNT(DISTINCT d.id)                                           AS total_dossiers,
    COUNT(c.id)                                                    AS total_cheques,
    SUM(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN 1 ELSE 0 END) AS nb_encours,
    COUNT(DISTINCT CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN d.id ELSE NULL END) AS nb_dossiers_encours,
    SUM(CASE WHEN d.statut='impaye' AND c.statut_cheque NOT IN ('regle','irrecouvrables') THEN 1 ELSE 0 END) AS nb_impaye,
    SUM(CASE WHEN d.statut IN('relance1','mdm') AND c.statut_cheque NOT IN ('regle','irrecouvrables') THEN 1 ELSE 0 END) AS nb_relance,
    SUM(CASE WHEN d.statut='recouvrement' AND c.statut_cheque NOT IN ('regle','irrecouvrables') THEN 1 ELSE 0 END) AS nb_recouvrement,
    SUM(CASE WHEN d.statut='judiciaire' AND c.statut_cheque NOT IN ('regle','irrecouvrables') THEN 1 ELSE 0 END) AS nb_judiciaire,
    SUM(CASE WHEN d.statut='amiable' AND c.statut_cheque NOT IN ('regle','irrecouvrables') THEN 1 ELSE 0 END) AS nb_amiable,
    SUM(CASE WHEN c.statut_cheque='regle' THEN 1 ELSE 0 END) AS nb_regle,
    SUM(CASE WHEN c.statut_cheque='irrecouvrables' THEN 1 ELSE 0 END) AS nb_irrecouvrable,
    ROUND(SUM(CASE WHEN c.statut_cheque NOT IN('regle','irrecouvrables')
              THEN MAX(0, c.montant - COALESCE(c.montant_rembourse, 0) - COALESCE(c.remise_principal, 0)) ELSE 0 END),3) AS encours,
    ROUND(SUM(CASE WHEN (d.statut='recouvrement' OR c.is_src=1) AND c.statut_cheque NOT IN('regle','irrecouvrables')
              THEN MAX(0, c.montant - COALESCE(c.montant_rembourse, 0) - COALESCE(c.remise_principal, 0)) ELSE 0 END),3) AS en_recouvrement,
    SUM(CASE WHEN (d.statut='recouvrement' OR c.is_src=1) AND c.statut_cheque NOT IN ('regle','irrecouvrables') THEN 1 ELSE 0 END) AS nb_recouvrement_cheques,
    ROUND(SUM(CASE WHEN (d.statut!='recouvrement' AND c.is_src=0) AND c.statut_cheque NOT IN('regle','irrecouvrables')
              THEN MAX(0, c.montant - COALESCE(c.montant_rembourse, 0) - COALESCE(c.remise_principal, 0)) ELSE 0 END),3) AS encours_interne,
    SUM(CASE WHEN (d.statut!='recouvrement' AND c.is_src=0) AND c.statut_cheque NOT IN ('regle','irrecouvrables') THEN 1 ELSE 0 END) AS nb_encours_interne,
    ROUND(SUM(CASE WHEN c.statut_cheque NOT IN('regle','irrecouvrables')
              THEN MAX(0, c.montant - COALESCE(c.montant_rembourse, 0) - COALESCE(c.remise_principal, 0))
                   * COALESCE(d.taux_interet, 8.0) / 100.0
                   * (MAX(0, CAST(julianday('now') - julianday(
                       CASE
                           WHEN COALESCE(c.type_effet,'cheque')='traite' AND COALESCE(c.date_echeance,'')!='' THEN c.date_echeance
                           WHEN COALESCE(c.date_presentation,'')!='' THEN c.date_presentation
                           ELSE c.date_cheque
                       END
                   ) AS REAL)) / 365.0)
              ELSE 0 END),3)                                                                          AS interets_courus,
    ROUND(SUM(CASE WHEN c.statut_cheque NOT IN('regle','irrecouvrables')
              THEN MAX(0, c.montant - COALESCE(c.montant_rembourse, 0) - COALESCE(c.remise_principal, 0))
                   + MAX(0, c.montant - COALESCE(c.montant_rembourse, 0) - COALESCE(c.remise_principal, 0))
                     * COALESCE(d.taux_interet, 8.0) / 100.0
                     * (MAX(0, CAST(julianday('now') - julianday(
                         CASE
                             WHEN COALESCE(c.type_effet,'cheque')='traite' AND COALESCE(c.date_echeance,'')!='' THEN c.date_echeance
                             WHEN COALESCE(c.date_presentation,'')!='' THEN c.date_presentation
                             ELSE c.date_cheque
                         END
                     ) AS REAL)) / 365.0)
                   + CAST(COALESCE((SELECT valeur FROM parametres WHERE cle='frais_bancaires_defaut'), '10.0') AS REAL)
                   + COALESCE(c.frais_protet, 0)
              ELSE 0 END),3)                                                                          AS total_creance,
    ROUND(SUM(COALESCE(c.montant_rembourse, 0)),3)                  AS regle_montant,
    ROUND(SUM(CASE WHEN c.statut_cheque='irrecouvrables'
              THEN MAX(0, c.montant - COALESCE(c.montant_rembourse, 0) - COALESCE(c.remise_principal, 0)) ELSE 0 END),3) AS irr_montant,
    (SELECT ROUND(SUM(montant_verse),3) FROM paiements WHERE (mode_paiement LIKE '%Espèce%' OR mode_paiement LIKE '%Chèque%') AND is_remis_caisse = 0) AS total_a_remettre
FROM dossiers d
LEFT JOIN cheques c ON c.dossier_id=d.id;

-- Vue pour algorithme d'appels (scoring amélioré)
CREATE VIEW IF NOT EXISTS v_appels AS
SELECT
    d.id, d.numero_dossier, d.priorite_score, d.statut,
    d.next_action_date, d.next_action_type, d.taux_interet,
    de.raison_sociale, de.telephone, de.telephone2, de.email, de.risque,
    COUNT(c.id)              AS nb_cheques,
    ROUND(SUM(c.montant),3)  AS montant_total,
    MIN(c.date_cheque)       AS date_premier_cheque,
    CAST(julianday('now') - julianday(MIN(c.date_cheque)) AS INTEGER)
        AS anciennete_jours,
    COALESCE(MIN(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN
        MAX(0,
            (CASE
                WHEN COALESCE(c.type_effet,'cheque')='traite' AND COALESCE(c.acceptee,1)=1 THEN 1095
                WHEN COALESCE(c.type_effet,'cheque')='traite' THEN 365
                WHEN (COALESCE(c.attestation,0)=1 OR COALESCE(c.date_presentation,'')!='')
                     AND c.montant <= 5000 THEN 5475
                WHEN (COALESCE(c.attestation,0)=1 OR COALESCE(c.date_presentation,'')!='') THEN 1095
                ELSE 180
            END)
            - CAST(julianday('now') - julianday(
                CASE
                    WHEN COALESCE(c.type_effet,'cheque')='traite' AND COALESCE(c.acceptee,1)=0 AND COALESCE(c.protet_date,'')!='' THEN c.protet_date
                    WHEN COALESCE(c.type_effet,'cheque')='traite' AND COALESCE(c.date_echeance,'')!='' THEN c.date_echeance
                    WHEN COALESCE(c.type_effet,'cheque')='cheque' AND COALESCE(c.date_presentation,'')!='' THEN c.date_presentation
                    WHEN COALESCE(c.type_effet,'cheque')='cheque' AND COALESCE(c.attestation,0)=1 THEN c.date_cheque
                    WHEN COALESCE(c.type_effet,'cheque')='cheque' THEN date(c.date_cheque, '+8 days')
                    ELSE c.date_cheque
                END
            ) AS INTEGER)
        )
    ELSE NULL END), 0) AS jours_avant_prescription,
    (SELECT MAX(date_action) FROM actions a WHERE a.dossier_id=d.id)
        AS derniere_action,

    -- ── Colonnes scoring enrichies ──────────────────────────────────────
    -- Incidents : actions à résultat négatif (refus, injoignable, sans suite, contestation)
    COALESCE((SELECT COUNT(*) FROM actions a WHERE a.dossier_id=d.id
        AND a.resultat IN ('Répondu — refus de payer','Absent / injoignable',
                           'Sans suite','Répondu — contestation')), 0)
        AS nb_incidents,

    -- Promesses rompues : promesses de paiement sans paiement reçu dans les 30 jours
    COALESCE((SELECT COUNT(*) FROM actions a2 WHERE a2.dossier_id=d.id
        AND a2.resultat='Répondu — promesse de paiement'
        AND NOT EXISTS (SELECT 1 FROM paiements p WHERE p.dossier_id=d.id
            AND p.date_paiement > a2.date_action
            AND p.date_paiement <= date(a2.date_action, '+30 days'))), 0)
        AS nb_promesses_rompues,

    -- Effort de relance : nombre total d'actions enregistrées
    COALESCE((SELECT COUNT(*) FROM actions a3 WHERE a3.dossier_id=d.id), 0)
        AS nb_actions_total,

    -- Rupture accord : échéances en attente dont la date est dépassée
    CASE WHEN EXISTS(SELECT 1 FROM echeances e
        WHERE e.dossier_id=d.id AND e.statut='attente'
          AND e.date_echeance < date('now'))
    THEN 1 ELSE 0 END AS rupture_accord,

    -- Retard sur RDV planifié (next_action_date dépassée)
    CASE WHEN d.next_action_date != '' AND d.next_action_date < date('now')
        THEN CAST(julianday('now') - julianday(d.next_action_date) AS INTEGER)
        ELSE 0 END AS jours_retard_rdv,

    -- Date de retour (pour affichage)
    d.next_action_date AS date_retour

FROM dossiers d
JOIN debiteurs de ON d.debiteur_id=de.id
LEFT JOIN cheques c ON c.dossier_id=d.id
WHERE d.statut NOT IN ('regle','irrecouvrables')
GROUP BY d.id;
"""

FTS = """
CREATE VIRTUAL TABLE IF NOT EXISTS fts_dossiers USING fts5(
    numero_dossier, raison_sociale, telephone, banques, numeros_cheques,
    tokenize='unicode61 remove_diacritics 1'
);
"""

# ═════════════════════════════════════════════════════════════════════════════
def _get_conn() -> sqlite3.Connection:
    if not hasattr(_local, "conn") or _local.conn is None:
        conn = sqlite3.connect(str(DB_PATH), check_same_thread=False,
                               timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute("PRAGMA cache_size=-8000")
        _local.conn = conn
    return _local.conn


def _migrate_db(conn: sqlite3.Connection):
    """Ajoute les colonnes manquantes sur une DB existante (migration sans perte)."""
    migrations = [
        # chèques : nouvelles colonnes
        "ALTER TABLE cheques ADD COLUMN montant_rembourse REAL DEFAULT 0",
        "ALTER TABLE cheques ADD COLUMN remise_principal  REAL DEFAULT 0",
        "ALTER TABLE cheques ADD COLUMN date_remboursement TEXT DEFAULT ''",
        # ARP
        "ALTER TABLE cheques ADD COLUMN arp_recue INTEGER DEFAULT 0",
        "ALTER TABLE cheques ADD COLUMN arp_date  TEXT DEFAULT ''",
        "ALTER TABLE cheques ADD COLUMN arp_ref   TEXT DEFAULT ''",
        # Paiements : agent et remise caisse
        "ALTER TABLE paiements ADD COLUMN agent_nom TEXT DEFAULT ''",
        "ALTER TABLE paiements ADD COLUMN is_remis_caisse INTEGER DEFAULT 0",
        "ALTER TABLE paiements ADD COLUMN date_remise_caisse TEXT DEFAULT ''",
        # SRC : Société de recouvrement
        "ALTER TABLE cheques ADD COLUMN is_src INTEGER DEFAULT 0",
        "ALTER TABLE cheques ADD COLUMN src_nom TEXT DEFAULT ''",
        "ALTER TABLE cheques ADD COLUMN date_envoi_src TEXT DEFAULT ''",
        "ALTER TABLE cheques ADD COLUMN emplacement_physique TEXT DEFAULT 'Bureau'",
        "ALTER TABLE cheques ADD COLUMN date_emplacement TEXT DEFAULT ''",
        "ALTER TABLE paiements ADD COLUMN frais_src REAL DEFAULT 0",
        # Agents : sécurité et rôles
        "ALTER TABLE agents ADD COLUMN password TEXT DEFAULT ''",
        "ALTER TABLE agents ADD COLUMN role TEXT DEFAULT 'agent'",
        "UPDATE agents SET role = 'admin' WHERE nom = 'Agent Principal'",
        # Dossiers : certificat de paiement & chèques : société émettrice
        "ALTER TABLE dossiers ADD COLUMN societe_id INTEGER REFERENCES societes(id)",
        "ALTER TABLE dossiers ADD COLUMN certificat_paiement INTEGER DEFAULT 0",
        "ALTER TABLE dossiers ADD COLUMN certificat_paiement_date TEXT DEFAULT ''",
        "ALTER TABLE dossiers ADD COLUMN certificat_paiement_ref TEXT DEFAULT ''",
        "ALTER TABLE cheques ADD COLUMN societe_id INTEGER REFERENCES societes(id)",
        # Chèques : certificat de paiement par chèque
        "ALTER TABLE cheques ADD COLUMN certificat_paiement INTEGER DEFAULT 0",
        "ALTER TABLE cheques ADD COLUMN certificat_paiement_date TEXT DEFAULT ''",
        "ALTER TABLE cheques ADD COLUMN certificat_paiement_ref TEXT DEFAULT ''",
        # Migrer un éventuel certificat stocké au niveau dossier vers ses chèques
        "UPDATE cheques SET certificat_paiement = 1, certificat_paiement_date = COALESCE((SELECT certificat_paiement_date FROM dossiers WHERE dossiers.id = cheques.dossier_id), ''), certificat_paiement_ref = COALESCE((SELECT certificat_paiement_ref FROM dossiers WHERE dossiers.id = cheques.dossier_id), '') WHERE COALESCE(certificat_paiement, 0) = 0 AND EXISTS (SELECT 1 FROM dossiers WHERE dossiers.id = cheques.dossier_id AND COALESCE(dossiers.certificat_paiement, 0) = 1)",
        # Sociétés : gérant de la société émettrice
        "ALTER TABLE societes ADD COLUMN gerant_fr TEXT DEFAULT ''",
        "ALTER TABLE societes ADD COLUMN gerant_ar TEXT DEFAULT ''",
        "ALTER TABLE societes ADD COLUMN gerant_cin TEXT DEFAULT ''",
        "ALTER TABLE societes ADD COLUMN gerant_cin_date TEXT DEFAULT ''",
        "ALTER TABLE societes ADD COLUMN type_personne TEXT DEFAULT 'morale'",
        "UPDATE societes SET type_personne = 'morale' WHERE type_personne IS NULL OR type_personne = ''",
        # Migrer une éventuelle société stockée sur le dossier vers ses chèques
        "UPDATE cheques SET societe_id = (SELECT societe_id FROM dossiers WHERE dossiers.id = cheques.dossier_id) WHERE societe_id IS NULL AND (SELECT societe_id FROM dossiers WHERE dossiers.id = cheques.dossier_id) IS NOT NULL",
        # Correction : Remplir l'agent des paiements précédents depuis le dossier
        "UPDATE paiements SET agent_nom = (SELECT agent_responsable FROM dossiers WHERE dossiers.id = paiements.dossier_id) WHERE agent_nom IS NULL OR agent_nom = ''",
        # Conformité loi tunisienne & support traites / lettres de change
        "ALTER TABLE cheques ADD COLUMN type_effet TEXT DEFAULT 'cheque'",
        "ALTER TABLE cheques ADD COLUMN date_presentation TEXT DEFAULT ''",
        "ALTER TABLE cheques ADD COLUMN date_echeance TEXT DEFAULT ''",
        "ALTER TABLE cheques ADD COLUMN acceptee INTEGER DEFAULT 1",
        "ALTER TABLE cheques ADD COLUMN avaliseur TEXT DEFAULT ''",
        "ALTER TABLE cheques ADD COLUMN sans_protet INTEGER DEFAULT 0",
        "ALTER TABLE cheques ADD COLUMN protet_recu INTEGER DEFAULT 0",
        "ALTER TABLE cheques ADD COLUMN protet_date TEXT DEFAULT ''",
        "ALTER TABLE cheques ADD COLUMN huissier_nom TEXT DEFAULT ''",
        "ALTER TABLE cheques ADD COLUMN frais_protet REAL DEFAULT 0",
        "ALTER TABLE cheques ADD COLUMN injonction_statut TEXT DEFAULT ''",
        "ALTER TABLE cheques ADD COLUMN injonction_ref TEXT DEFAULT ''",
        "ALTER TABLE cheques ADD COLUMN injonction_date TEXT DEFAULT ''",
        "ALTER TABLE cheques ADD COLUMN rib_tire TEXT DEFAULT ''",
        "UPDATE cheques SET type_effet = 'cheque' WHERE type_effet IS NULL OR type_effet = ''",
        "CREATE INDEX IF NOT EXISTS idx_chq_type ON cheques(type_effet)",
        "INSERT OR IGNORE INTO parametres VALUES ('delai_regularisation_bancaire', '7', 'Délai bancaire régularisation (j ouvrables — Loi 2024-41)')",
        "INSERT OR IGNORE INTO parametres VALUES ('delai_conciliation_mois', '9', 'Durée max conciliation / échelonnement (mois — Loi 2024-41)')",
        "INSERT OR IGNORE INTO parametres VALUES ('seuil_penal_cheque', '5000', 'Seuil pénal chèque sans provision (DT — Loi 2024-41)')",
        "INSERT OR IGNORE INTO parametres VALUES ('plafond_cheque_dt', '30000', 'Plafond légal nouveau chèque (DT — Loi 2024-41)')",
        "INSERT OR IGNORE INTO parametres VALUES ('date_entree_loi_2024', '2025-02-02', 'Date entrée en vigueur Loi n° 2024-41')",
    ]
    for sql in migrations:
        try:
            conn.execute(sql)
            conn.commit()
        except Exception:
            pass   # colonne déjà présente → ignorer
    # Supprimer l'ancienne vue pour la recréer avec la nouvelle définition
    for view in ["v_dossiers", "v_stats", "v_appels"]:
        try:
            conn.execute(f"DROP VIEW IF EXISTS {view}")
            conn.commit()
        except Exception:
            pass

    # Correction forcée des agents sur paiements vides
    try:
        conn.execute("""
            UPDATE paiements 
            SET agent_nom = (
                SELECT COALESCE(NULLIF(agent_responsable, ''), 'Agent Principal')
                FROM dossiers 
                WHERE dossiers.id = paiements.dossier_id
            ) 
            WHERE (agent_nom IS NULL OR agent_nom = '' OR agent_nom = 'None')
        """)
        conn.commit()
        log.info("Correction des agents sur paiements effectuée (défaut: Agent Principal).")
    except Exception as e:
        log.warning(f"Erreur lors de la correction des agents : {e}")


def init_db(path: str | None = None):
    global DB_PATH
    if path:
        DB_PATH = Path(path)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = _get_conn()
    # Migration des colonnes manquantes d'abord
    _migrate_db(conn)
    conn.executescript(SCHEMA)
    conn.executescript(TRIGGERS)
    conn.executescript(VIEWS)
    # Initialiser la table `societes` à partir des paramètres existants si vide
    try:
        nb_soc = conn.execute("SELECT COUNT(*) FROM societes").fetchone()[0]
        if nb_soc == 0:
            rows = conn.execute("SELECT cle, valeur FROM parametres").fetchall()
            params = {r[0]: r[1] for r in rows}
            soc_nom = (params.get("att_entete_fr_titre") or params.get("raison_sociale_societe") or "Société Principale").strip()
            mf = (params.get("matricule_fiscal") or "").strip()
            fr_det_def = f"Matricule Fiscal : {mf}" if mf else ""
            ar_det_def = f"المعرف الجبائي : {mf}" if mf else ""
            conn.execute("""
                INSERT INTO societes (
                    nom, matricule_fiscal,
                    entete_fr_titre, entete_fr_sous_titre, entete_fr_details, ville_fr, pied_fr,
                    entete_ar_titre, entete_ar_sous_titre, entete_ar_details, ville_ar, pied_ar,
                    logo_path, est_defaut, actif
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,1,1)
            """, (
                soc_nom,
                mf,
                params.get("att_entete_fr_titre") or soc_nom,
                params.get("att_entete_fr_sous_titre", ""),
                params.get("att_entete_fr_details") if "att_entete_fr_details" in params else fr_det_def,
                params.get("att_ville_fr") or "Tunis",
                params.get("att_pied_fr", ""),
                params.get("att_entete_ar_titre") or soc_nom,
                params.get("att_entete_ar_sous_titre", ""),
                params.get("att_entete_ar_details") if "att_entete_ar_details" in params else ar_det_def,
                params.get("att_ville_ar") or "تونس",
                params.get("att_pied_ar", ""),
                params.get("att_logo_path", ""),
            ))
            conn.commit()
    except Exception as e:
        log.warning(f"Initialisation table societes : {e}")
    # Créer la table FTS si absente SANS détruire l'index existant.
    # Reconstruction uniquement si l'index est vide ou désynchronisé
    # (le DROP TABLE systématique d'avant vidait l'index à chaque démarrage).
    try:
        conn.executescript(FTS)
        nb_fts = conn.execute("SELECT COUNT(*) FROM fts_dossiers").fetchone()[0]
        nb_dossiers = conn.execute("SELECT COUNT(*) FROM dossiers").fetchone()[0]
        if nb_fts != nb_dossiers:
            fts_rebuild()
    except Exception:
        pass
    log.info(f"SQLite DB prête : {DB_PATH}  ({DB_PATH.stat().st_size//1024} Ko)")


def close_db():
    if hasattr(_local, "conn") and _local.conn:
        try:
            _local.conn.execute("PRAGMA optimize")
            _local.conn.close()
        except Exception:
            pass
        _local.conn = None


def query(sql: str, params=()) -> list[dict]:
    return [dict(r) for r in _get_conn().execute(sql, params).fetchall()]


def execute(sql: str, params=(), returning: bool = False) -> int:
    conn = _get_conn()
    cur  = conn.execute(sql, params)
    conn.commit()
    return cur.lastrowid if cur.lastrowid is not None else 0


def executemany(sql: str, params_list: list):
    conn = _get_conn()
    conn.executemany(sql, params_list)
    conn.commit()


class DB:
    def __enter__(self):
        _get_conn().execute("BEGIN")
        return _get_conn()

    def __exit__(self, exc_type, *_):
        conn = _get_conn()
        try:
            conn.execute("ROLLBACK" if exc_type else "COMMIT")
        except Exception:
            pass


# ── FTS ───────────────────────────────────────────────────────────────────
def fts_insert(dossier_id: int, numero: str, nom: str,
               tel: str, banques: str):
    try:
        conn = _get_conn()
        conn.execute(
            "INSERT INTO fts_dossiers(rowid,numero_dossier,raison_sociale,"
            "telephone,banques) VALUES(?,?,?,?,?)",
            (dossier_id, numero or "", nom or "", tel or "", banques or "")
        )
        conn.commit()
    except Exception:
        pass


def fts_rebuild():
    try:
        conn = _get_conn()
        conn.execute("DELETE FROM fts_dossiers")
        conn.execute("""
            INSERT INTO fts_dossiers(rowid,numero_dossier,raison_sociale,
                                     telephone,banques,numeros_cheques)
            SELECT d.id, d.numero_dossier,
                   COALESCE(de.raison_sociale,''),
                   COALESCE(de.telephone,''),
                   COALESCE(GROUP_CONCAT(DISTINCT c.banque),''),
                   COALESCE(GROUP_CONCAT(DISTINCT c.numero_cheque),'')
            FROM dossiers d
            LEFT JOIN debiteurs de ON d.debiteur_id=de.id
            LEFT JOIN cheques   c  ON c.dossier_id=d.id
            GROUP BY d.id
        """)
        conn.commit()
        log.info("Index FTS5 reconstruit")
    except Exception as e:
        log.warning(f"FTS rebuild ignoré : {e}")


def fts_search(text: str, limit: int = 300) -> list[int]:
    try:
        rows = _get_conn().execute(
            "SELECT rowid FROM fts_dossiers WHERE fts_dossiers MATCH ?"
            " ORDER BY rank LIMIT ?",
            (text + "*", limit)
        ).fetchall()
        return [r[0] for r in rows]
    except Exception:
        return []


# ── Sauvegarde ────────────────────────────────────────────────────────────
def backup(label: str = "") -> Path:
    BAK_DIR.mkdir(parents=True, exist_ok=True)
    stamp    = datetime.now().strftime("%Y%m%d_%H%M%S")
    bak_path = BAK_DIR / f"cheques_{stamp}{'_'+label if label else ''}.db"
    src  = _get_conn()
    dest = sqlite3.connect(str(bak_path))
    try:
        src.backup(dest, pages=100)
        dest.close()
        log.info(f"Sauvegarde : {bak_path.name} ({bak_path.stat().st_size//1024} Ko)")
        _cleanup_old_backups(30)
        return bak_path
    except Exception as e:
        dest.close()
        bak_path.unlink(missing_ok=True)
        raise RuntimeError(f"Sauvegarde échouée : {e}") from e


def _cleanup_old_backups(keep: int = 30):
    """Ne purge que les sauvegardes automatiques (cheques_*_auto.db) ; préserve les sauvegardes manuelles/pre_*."""
    baks = sorted(BAK_DIR.glob("cheques_*_auto.db"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    for old in baks[keep:]:
        try:
            old.unlink()
        except Exception as e:
            log.warning(f"Suppression ancienne sauvegarde {old.name} impossible : {e}")


def list_backups() -> list[dict]:
    if not BAK_DIR.exists():
        return []
    baks = sorted(BAK_DIR.glob("cheques_*.db"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    return [{
        "name":    p.name,
        "path":    str(p),
        "size_ko": p.stat().st_size // 1024,
        "date":    datetime.fromtimestamp(p.stat().st_mtime).strftime("%d/%m/%Y %H:%M"),
    } for p in baks]


def restore(bak_path: str):
    close_db()
    shutil.copy2(bak_path, str(DB_PATH))
    log.info(f"DB restaurée depuis {bak_path}")
