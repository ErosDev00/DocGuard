# DocGuard — Guide d'utilisation (français)

> English version: [USER_GUIDE.en.md](USER_GUIDE.en.md)

DocGuard détecte les informations sensibles (identité, coordonnées, identifiants officiels, données financières, professionnelles, médicales, mentions confidentielles) dans vos documents **PDF, DOCX, TXT, PNG, JPEG**, vous laisse **vérifier chaque détection**, puis produit des **rapports** et une **copie masquée**. L'interface existe en **français et en anglais** (bouton **FR | EN** en haut à droite, le choix est mémorisé).

---
## 1. Installation

### Option A — Docker (recommandée, avec PostgreSQL, Tesseract et spaCy)
1. Installez Docker et Docker Compose.
2. Dans le dossier du projet : `cp .env.example .env` puis éditez `.env` :
   - `DOCGUARD_SECRET_KEY` : `python -c "import secrets;print(secrets.token_urlsafe(48))"`
   - `DOCGUARD_DATA_KEY` : `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`
   - `POSTGRES_PASSWORD`, `DOCGUARD_ADMIN_EMAIL`, `DOCGUARD_ADMIN_PASSWORD`.
3. `docker compose up -d --build` (compter plusieurs minutes si spaCy est inclus ; `WITH_SPACY=0` l'exclut).
4. Ouvrez **http://localhost:8000**.

> ⚠️ **Sauvegardez `DOCGUARD_DATA_KEY` à part.** Elle chiffre fichiers et résultats : sans elle, les données sont définitivement illisibles.

### Option B — Installation locale (démo / développement)
Prérequis : Python 3.10+ ; **Tesseract** pour l'OCR (`sudo apt install tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng` ; Windows : installeur UB-Mannheim, ajouté au PATH).
- Linux/macOS : `./run.sh` — Windows : `run.bat`
- Ouvrez **http://localhost:8000**. Base SQLite et clés générées automatiquement dans `storage/`.
- Au premier démarrage, si `DOCGUARD_ADMIN_PASSWORD` n'est pas défini, **le mot de passe administrateur est affiché dans la console** (une seule fois). Compte : `admin@docguard.local`.
- Sans Tesseract, l'application fonctionne mais les images et PDF scannés sont signalés « OCR indisponible ».
- NER statistique facultatif : `pip install spacy && python -m spacy download fr_core_news_sm en_core_web_sm`. Sans lui, un repli par règles et lexique de prénoms est utilisé (moins performant sur les noms). `GET /api/health` indique le moteur actif.

### Mise en production (minimum)
Placez DocGuard derrière un **reverse proxy HTTPS** (Caddy, Nginx, Traefik) ; ne l'exposez jamais en HTTP sur Internet. Sauvegardez régulièrement la base et le volume `storage`, et la clé de chiffrement séparément.

---
## 2. Rôles et droits

| Action | Lecteur | Analyste | Administrateur |
|---|:-:|:-:|:-:|
| Consulter documents partagés et résultats | ✅ (valeurs masquées) | ✅ | ✅ (tous) |
| Importer / analyser / supprimer ses documents | ❌ | ✅ | ✅ |
| Confirmer, rejeter, recatégoriser, ajouter | ❌ | ✅ (ses documents) | ✅ |
| Rapports PDF/CSV | ✅ | ✅ | ✅ |
| Copie masquée | ❌ | ✅ | ✅ |
| Partager un document | ❌ | ✅ | ✅ |
| Utilisateurs, catégories, règles, paramètres, audit | ❌ | ❌ | ✅ |

- Chaque utilisateur ne voit **que ses documents et ceux partagés avec lui** (l'administrateur voit tout). Ces contrôles sont faits **côté serveur**.
- Les **catégories à accès renforcé** (identifiants officiels, financier, médical) n'affichent leurs valeurs en clair qu'au **propriétaire** du document et aux administrateurs ; pour les autres, la valeur est masquée (🔒).

---
## 3. Parcours utilisateur

### 3.1 Connexion
Saisissez e-mail et mot de passe. Après **5 échecs**, le compte est verrouillé **15 minutes**. La session dure 60 minutes ; « Déconnexion » invalide immédiatement tous vos jetons. Changez votre mot de passe dans **Mon compte** (clic sur votre nom) : 10 caractères minimum avec majuscule, minuscule et chiffre.

### 3.2 Importer
Page **Documents** → glissez vos fichiers dans la zone ou cliquez pour choisir (jusqu'à 20 à la fois). Contrôles : extension autorisée, **type réel vérifié sur le contenu**, taille maximale (20 Mo par défaut), fichier non vide, non corrompu, PDF non protégé par mot de passe. Chaque rejet est expliqué dans une notification. Les fichiers sont **chiffrés au repos** et stockés sous un nom interne aléatoire.

### 3.3 Analyser
Cliquez **Analyser** : la tâche s'exécute en arrière-plan avec une barre de progression par page. Pipeline : extraction du texte (natif, ou **OCR** pour images et pages scannées) → détection par règles + reconnaissance d'entités → fusion des chevauchements → score de confiance.

Statuts : *En attente → En cours → Terminé* ; **Partiellement réussi** = au moins une page a un OCR faible/indisponible (le texte peut être incomplet : relisez le document) ; **En erreur**.

### 3.4 Examiner les résultats
Chaque détection a : catégorie, valeur, page, **confiance** (indicateur, pas une probabilité), source (`rule:email`, `heuristic`, `model:spacy`, `manual`…), statut.

Statuts de détection :
- **À examiner** — confiance au-dessus du seuil de la catégorie ;
- **À vérifier (confiance faible)** — sous le seuil : à traiter en priorité ;
- **Confirmée** / **Rejetée** (faux positif).

Outils : filtres (catégorie via les pastilles, statut, recherche de valeur, confiance ≥ 70 %), panneau **texte extrait avec surlignage** (jaune à examiner, orange à vérifier, vert confirmée, gris rejetée) : cliquer un surlignage sélectionne la ligne, cliquer une ligne affiche sa page.

Boutons de ligne : **✓** confirmer · **✗** rejeter · **↺** remettre à examiner · liste **Changer de catégorie** (confirme avec la nouvelle catégorie) · **⏱** historique (qui a décidé quoi et quand).

**Ajout manuel** : saisissez le texte exact vu sur la page affichée et choisissez une catégorie ; toutes ses occurrences sur la page sont ajoutées comme confirmées.

### 3.5 Exporter
- **Rapport PDF** : synthèse par catégorie, méthode/qualité d'extraction par page, liste des détections, avertissement de validation humaine.
- **Rapport CSV** (séparateur `;`, UTF-8 avec BOM pour Excel).
- **Copie masquée** : **uniquement les détections confirmées** sont masquées. L'original n'est jamais modifié. Un message vous avertit s'il reste des détections non examinées. Sans détection confirmée, la génération est refusée.

Les rapports ne contiennent que des **valeurs partiellement masquées** (ex. `j•••••••••••••••••••m`). Les exports sont chiffrés et supprimés après la durée de rétention.

Comportement du masquage selon le format :
| Format | Méthode |
|---|---|
| PDF | boîtes noires + **suppression réelle du texte** sous la boîte (et des pixels pour les pages scannées) ; métadonnées effacées |
| Image | rectangles noirs ; EXIF non recopié |
| TXT | remplacement par `[MASQUÉ]` / `[REDACTED]` selon la langue de l'interface |
| DOCX | remplacement de **toutes les occurrences** des valeurs confirmées par `█████` (corps, tableaux, en-têtes/pieds) ; si une valeur chevauche plusieurs styles, la mise en forme de ce paragraphe peut être simplifiée |

### 3.6 Partager et supprimer
**Partager** : cochez les utilisateurs autorisés (lecture seule). **Supprimer** : efface définitivement le document, ses analyses et exports (fichiers écrasés avant suppression).

---
## 4. Administration (rôle administrateur)
- **Utilisateurs** : créer, changer le rôle, activer/désactiver (lève aussi un verrouillage), réinitialiser un mot de passe. Toute modification invalide les sessions de la personne.
- **Catégories** : activer/désactiver, régler le **seuil de confiance** (s'applique aux prochaines analyses).
- **Règles personnalisées** : expression régulière + catégorie (ex. `DOS-\d{6}`). Les motifs invalides ou trop coûteux sont refusés.
- **Paramètres** : taille max d'upload, **durée de rétention** (0 = illimitée ; purge automatique horaire + bouton « Purger maintenant »), langues OCR (`fra+eng`), seuil de qualité OCR.
- **Journal d'audit** : connexions, imports, analyses, décisions, exports, suppressions — **identifiants techniques uniquement, jamais de contenu sensible**.

---
## 5. Conseils et limites (à lire)
- **Une détection automatique n'est pas une preuve.** Faux positifs et faux négatifs existent ; relisez avant toute diffusion.
- Les noms de personnes sont la catégorie la plus difficile : les règles de contexte (« Nom : », « Dr ») sont fiables ; sans spaCy, les noms hors contexte ne sont reconnus que s'ils commencent par un prénom courant du lexique intégré.
- OCR : qualité dépendante de la numérisation (≥ 200 dpi, droit, contrasté). Écriture manuscrite non prise en charge. Pages PDF avec rotation ou mélange texte/image non garantis.
- Les scores ne sont pas calibrés ; le jeu d'évaluation fourni (`backend/scripts/evaluate.py`) est **minuscule et synthétique** : mesurez sur vos propres documents avant toute décision.
- Les analyses sont exécutées par un pool de threads du serveur (`DOCGUARD_ANALYSIS_WORKERS`) ; au-delà d'une instance, prévoyez une file externe (Celery/Redis non inclus).

## 6. Dépannage
| Symptôme | Cause / solution |
|---|---|
| « OCR indisponible » | Installer Tesseract (+ `tesseract-ocr-fra`), redémarrer |
| `GET /api/health` → `ner: heuristic` | spaCy absent : normal, voir §1 |
| Compte verrouillé | Attendre 15 min ou admin : Désactiver puis Activer |
| Données illisibles après migration | `DOCGUARD_DATA_KEY` différente de l'originale |
| Fichier refusé « contenu ≠ extension » | Le fichier n'est pas du type annoncé |
| Analyse « En erreur » | Voir la console serveur (type d'erreur seulement) ; fichier corrompu probable |
| Téléchargement vide / 404 | Export expiré par la rétention : régénérez-le |

## 7. Pour les développeurs
`cd backend && pip install -r requirements-dev.txt && pytest` (12 tests) · API interactive : **/docs** · architecture : [ARCHITECTURE.md](ARCHITECTURE.md) · ajouter une langue d'interface : ajouter une clé (ex. `es`) à chaque entrée de `frontend/i18n.js`.
