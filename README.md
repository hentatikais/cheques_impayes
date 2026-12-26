# Gestion Chèques Impayés — Tunisie v7

Application desktop Python/PySide6 + SQLite embarqué.
Aucune installation de base de données requise.

## Démarrage rapide

```
pip install PySide6 reportlab openpyxl msoffcrypto-tool
python main.py
```

## Base pré-remplie (données réelles importées)

| Catégorie | Dossiers | Chèques | Montant |
|---|---|---|---|
| Impayés (BOITE) | 12 | — | 215 178 DT |
| En recouvrement SRC | 415 | — | 325 124 DT |
| Réglés (CLOT) | 205 | — | 644 799 DT |
| Irrécouvrables | 205 | — | 406 311 DT |
| **TOTAL** | **837** | **4 483** | **1 591 412 DT** |

## Modèle de données

```
DOSSIER (1)
  ├── DÉBITEUR (1)          raison_sociale, téléphone, banque
  ├── CHÈQUES (N)           n°chèque, banque, montant, date, motif
  ├── ACTIONS (N)           historique relances (appels, MDM, SRC…)
  ├── ÉCHÉANCES (N)         plan de paiement échelonné
  └── HISTORIQUE_NUMEROS    tous les N° successifs du dossier
```

## Numérotation des dossiers

| Source | Format | Exemple |
|---|---|---|
| Boîtes d'archive | BOITE{N}-{ordre:03d} | BOITE1-081 |
| Bordereaux SRC | GLOB{N}-{ordre:03d} | GLOB4-057 |
| Dossiers clôturés | CLOT{N}-{ordre:03d} | CLOT3-120 |
| Irrécouvrables | IRR{N}-{ordre:03d} | IRR2-003 |
| N° SRC (1070.xxx) | conservé dans historique_numeros | 1070.257 |

## Détection des trajectoires (371 dossiers)

L'importateur reconstruit automatiquement les transitions d'état via 3 clés :
1. **N° SRC** `1070.XXX` — liaison la plus fiable
2. **Nom + N° chèque** — si numéro non vide
3. **Nom + Montant** — liaison probabiliste

Trajectoires détectées :

| Trajectoire | Nb | Statut final |
|---|---|---|
| GLOBAL → IRRECOUV | 180 | irrecouvrables |
| BOITE → CLOT | 76 | réglé |
| CLOT → GLOBAL | 75 | recouvrement |
| CLOT → GLOBAL → IRRECOUV | 20 | irrecouvrables |
| Autres | 20 | selon étapes |

## Fusion inter-boites (débiteurs multi-boites)

Détection des dossiers d'un même débiteur répartis dans plusieurs boites :
- Critère 1 : même `debiteur_id` (fusion sûre)
- Critère 2 : noms similaires + même banque (inversion prénom/nom tolérée)

## Algorithme de scoring (priorité d'appel)

9 critères pondérables sur 100 pts :

| Critère | Poids défaut |
|---|---|
| Montant total des chèques | 25 |
| Ancienneté (jours depuis retour) | 20 |
| Risque prescription (1 an CC art.411) | 15 |
| Délai depuis dernière relance | 10 |
| Intérêts légaux cumulés | 8 |
| Manque de réactivité débiteur | 8 |
| Nombre de chèques (frais) | 5 |
| Incidents antérieurs | 5 |
| Accord rompu | 4 |

Niveaux : **Critique** ≥ 70 · **Prioritaire** 40–70 · **Surveiller** 20–40 · **Pause** < 20

## Référentiel légal tunisien intégré

- CC art. 410 : délai présentation 20 jours
- CC art. 411 : recours porteur 1 an
- CC art. 412 : prescription 6 mois endosseurs
- CP art. 411 bis : chèque sans provision — pénal
- Taux BCT configurable (défaut 8 %/an)
- Timbre de quittance 0,600 DT

## Structure du projet

```
cheques_impayes/
├── main.py                     Point d'entrée
├── cheques.db                  Base SQLite (837 dossiers, 4483 chèques)
├── requirements.txt
├── LANCER.bat                  Raccourci Windows
├── core/
│   ├── database.py             SQLite + WAL + FTS5 + sauvegarde
│   ├── dao.py                  Toutes les requêtes SQL
│   └── scoring.py              Algorithme de priorité
├── ui/
│   ├── main_window.py          Fenêtre principale
│   ├── font_helper.py          Polices cross-platform
│   ├── widgets.py              Composants réutilisables
│   ├── tabs/                   7 onglets principaux
│   └── dialogs/                8 dialogues
├── reports/
│   └── pdf_generator.py        Rapports + bordereaux PDF
└── utils/
    └── importer_excel.py       Importateur Excel avec détection trajectoires
```
