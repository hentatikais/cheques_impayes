# Gestion Chèques & Traites Impayés — Tunisie

Application desktop Windows en **Python / PySide6** avec base **SQLite embarquée** (FTS5, WAL), packagée avec **Nuitka** et mise à jour automatique via **Velopack**.

## Fonctionnalités principales

- **Gestion des dossiers & effets (1 dossier / N effets)** : prise en charge des **chèques impayés** et des **traites / lettres de change (كمبيالة)** avec numérotation, boîtes d'archive et suivi des emplacements physiques.
- **Conformité légale tunisienne (Loi n° 2024-41 & Code de Commerce)** :
  - Seuil pénal > 5 000 DT et plafond post-02/02/2025 pour les chèques.
  - Calcul des intérêts légaux titre par titre (taux BCT configurable, 8 %/an par défaut).
  - Suivi des délais de prescription (pénal 3 ans art. 5 CPP / civil 15 ans art. 402 COC ; traites acceptées / non acceptées art. 335 C.com), ARP et protêts.
- **Attestations de paiement (FR / AR / Bilingue)** :
  - Gestion multi-sociétés émettrices (personne morale ou physique, gérant, CIN, en-têtes FR/AR et logo).
  - Sélection des chèques concernés, mode groupé ou **1 attestation séparée par chèque**, alerte multi-créditeurs, aperçu A4 et export PDF vectoriel.
- **Recouvrement & Trésorerie** :
  - Relances prioritaires avec scoring configurable.
  - Portefeuille SRC (remises, règlements, retours, bordereaux PDF).
  - Échéanciers de paiement, encaissements, remises en caisse et **journal d'audit**.
- **Import / Export** :
  - Import Excel (`.xlsx`) avec détection des fusions et trajectoires.
  - Export Excel (`.xlsx`) et CSV sécurisé des listes filtrées et du classement par société.

## Téléchargement & Installation (Windows)

Téléchargez la dernière version de l'installateur (**`ChequesImpayes-win-Setup.exe`**) depuis la page des releases :

👉 **[Télécharger la dernière release](https://github.com/hentatikais/cheques_impayes/releases/latest)**

- Installation sans droits administrateur dans `%LOCALAPPDATA%\ChequesImpayes`.
- Mises à jour automatiques intégrées via **Velopack** (**📁 Fichier → 🔄 Vérifier les mises à jour…**).
- Vos données (`cheques.db`, `backups/`, `app.log`) sont stockées séparément dans `%LOCALAPPDATA%\ChequesImpayes\data` et ne sont jamais écrasées lors d'une mise à jour.

## Démarrage rapide (développement)

```powershell
pip install -r requirements.txt
python main.py
```

La base SQLite locale (`cheques.db`) est créée automatiquement au premier lancement et n'est jamais versionnée dans Git.

## Compilation & Distribution (Nuitka + Velopack)

Prérequis : Python 3.12+, `.NET 8 SDK` et `dotnet tool install -g vpk`.

```powershell
# Build local rapide (sans LTO)
.\build_velopack.ps1 -Fast

# Build release optimisé (LTO activé)
.\build_velopack.ps1 -Version 1.0.0
```

En mode packagé (Velopack), les données utilisateur (`cheques.db`, `backups/`, `app.log`) sont stockées dans `%LOCALAPPDATA%\ChequesImpayes\data` afin d'être intégralement préservées lors des mises à jour automatiques.

## Structure du projet

```text
cheques_impayes/
├── main.py                      Point d'entrée + bootstrap Velopack
├── version.py                   Version et URL de mise à jour
├── build_velopack.ps1           Script de build Nuitka + Velopack
├── requirements.txt             Dépendances Python
├── assets/                      Ressources graphiques embarquées
├── core/
│   ├── paths.py                 Résolution des chemins (dev / packagé)
│   ├── database.py              SQLite + WAL + FTS5 + sauvegardes auto
│   ├── dao.py                   Accès aux données, sécurité PBKDF2 & audit
│   ├── scoring.py               Algorithme de priorité de recouvrement
│   ├── export.py                Export Excel (.xlsx) et CSV sécurisé
│   └── updater.py               Mises à jour automatiques Velopack
├── ui/
│   ├── main_window.py           Fenêtre principale
│   ├── widgets.py               Composants UI réutilisables
│   ├── tabs/                    Modules principaux (Tableau de bord, Dossiers, Chèques, SRC…)
│   └── dialogs/                 Fiches, paiements, attestations, bordereaux
├── reports/
│   ├── pdf_generator.py         Rapports & bordereaux PDF (ReportLab)
│   └── attestation_generator.py Attestations de paiement FR / AR / Bilingue
└── utils/
    ├── importer_excel.py        Importateur Excel
    └── print_helper.py          Impression directe
```
