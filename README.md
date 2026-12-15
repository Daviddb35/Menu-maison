# Menu Maison

Application web auto-hébergée pour planifier les menus familiaux sur **1 à 4 semaines**, pensée pour **2 adultes et 2 enfants**, **avec régimes configurables** (avec ou sans poisson, sans porc, pescétarien, végétarien…), et optimisée pour la **diversité des repas** (protéines, légumes, féculents, rotation naturelle et gestion des restes).

---

## Fonctionnalités principales

- **Grille de semaine interactive (Midi & Soir)** :
  - Chaque créneau bascule en 1 clic entre **Auto** (rempli par le générateur), **Restes** (reprend automatiquement le plat de la veille au soir), **Libre** (plat manuel ou texte libre type *« Raclette avec amis »*) et **Vide** (non planifié).
  - **Modèle de semaine type** personnalisable (par défaut : soirs de semaine + week-ends complets en Auto, mardi et jeudi midi en Restes).
- **Générateur par solveur de contraintes (`Google OR-Tools CP-SAT`)** :
  - Résout 1 à 4 semaines en moins d’une seconde, 100 % en local.
  - Évite d’enchaîner la même viande, le même légume ou le même féculent.
  - Respecte les délais de retour (*cooldown*) selon la fréquence du plat (*Coup de cœur*, *Habituel*, *Occasionnel*).
  - Privilégie les plats rapides les soirs de semaine et les plats adaptés aux restes avant un midi marqué *Restes*.
  - Permet de **verrouiller** (cadenas) ses coups de cœur avant de régénérer le reste, ou d’échanger deux repas.
- **Carnet de plats + Import en masse** :
  - 60 plats familiaux pré-remplis (catégorie *Idées* : volaille, viandes, poisson et végétarien).
  - Import en masse par simple copier-coller (un plat par ligne) ou JSON structuré (idéal pour injecter vos menus après OCR).
- **Calories discrètes** :
  - Estimation simple cachée par défaut (activable dans les *Réglages* si besoin).

---

## Importer des plats et formater de nouveaux menus

### Fichiers de menus inclus dans le dépôt

Deux fichiers prêts à importer se trouvent à la racine du dépôt :

- `menus_ocr_maison.json` (**76 plats** faits maison issus d'OCR) — à importer dans la catégorie **Mes plats (faits maison)**.
- `menus_idees_personnalisees.json` (**20 idées** personnalisées) — à importer dans la catégorie **Idées**.

**Procédure dans l'application :**

1. Ouvrez l'onglet **Mes plats** puis cliquez sur **Importer**.
2. Choisissez la destination dans le menu déroulant (*Mes plats (faits maison)* ou *Idées*).
3. Collez le contenu complet du fichier (ou votre propre liste) puis cliquez sur **Importer**.
4. Les doublons (même nom, insensible à la casse et aux espaces en début/fin) sont automatiquement ignorés.

### Mode 1 : Liste simple (texte brut)

Collez simplement **un plat par ligne**. Les puces (`-`, `*`, `•`) et numérotations (`1.`, `2)`) en début de ligne sont retirées automatiquement. Tous les autres attributs prennent leur valeur par défaut et peuvent être ajustés ensuite dans la fiche du plat :

```text
Poulet rôti & haricots verts
Spaghettis bolognaise
Quiche lorraine & salade
```

### Mode 2 : Format JSON structuré (recommandé)

Collez un tableau JSON `[ { ... }, { ... } ]`. **Seul le champ `name` est obligatoire** ; tous les autres champs sont optionnels et prennent une valeur par défaut s'ils sont omis.

| Champ | Type | Valeurs acceptées | Défaut |
| :--- | :--- | :--- | :--- |
| `name` | string | 1 à 160 caractères | *(obligatoire)* |
| `protein_type` | string | `volaille`, `viande_rouge`, `porc`, `poisson`, `oeufs_vege` | `volaille` |
| `main_veggie` | string | 1 à 80 caractères (converti en minuscules) | `légumes variés` |
| `veggie_level` | int | `1` (peu), `2` (moyen), `3` (riche en légumes) | `2` |
| `starch_type` | string | `pates`, `riz`, `pommes_de_terre`, `legumineuses`, `pain_pate`, `semoule_cereales`, `aucun` | `aucun` |
| `richness` | string | `leger`, `equilibre`, `gourmand` | `equilibre` |
| `calories_est` | int \| null | `100` à `2000` (calculé auto si omis : `420` / `560` / `740`) | selon `richness` |
| `is_quick` | bool | `true` / `false` (préparation rapide < 30 min) | `true` |
| `leftover_friendly` | bool | `true` / `false` (adapté pour les restes du lendemain) | `true` |
| `kid_friendly` | bool | `true` / `false` | `true` |
| `season` | string | `toute_saison`, `printemps_ete`, `automne_hiver` | `toute_saison` |
| `frequency` | string | `favori`, `normal`, `occasionnel` | `normal` |
| `notes` | string | 0 à 500 caractères | `""` |

> **Note :** La catégorie (**Mes plats (faits maison)** ou **Idées**) se choisit dans le menu déroulant de la fenêtre d'import, et non dans les objets JSON.

**Exemple JSON prêt à copier-coller :**

```json
[
  {
    "name": "Poulet rôti, pommes de terre & haricots verts",
    "protein_type": "volaille",
    "main_veggie": "haricots verts",
    "veggie_level": 2,
    "starch_type": "pommes_de_terre",
    "richness": "equilibre",
    "is_quick": false,
    "leftover_friendly": true,
    "kid_friendly": true,
    "season": "toute_saison",
    "frequency": "favori",
    "notes": ""
  },
  {
    "name": "Dahl de lentilles corail, épinards & riz",
    "protein_type": "oeufs_vege",
    "main_veggie": "épinards",
    "veggie_level": 3,
    "starch_type": "riz",
    "richness": "leger",
    "is_quick": true,
    "leftover_friendly": true,
    "kid_friendly": true,
    "season": "toute_saison",
    "frequency": "normal",
    "notes": ""
  }
]
```

**Astuce OCR / IA pour formater de nouveaux menus :**

Si vous partez d'une photo de planning ou d'une liste manuscrite, vous pouvez utiliser ce prompt avec une IA pour obtenir directement un JSON importable :

> Transforme cette liste de plats en un tableau JSON valide sans texte autour, avec exactement ces champs pour chaque plat : `name` (string), `protein_type` (`volaille` | `viande_rouge` | `porc` | `poisson` | `oeufs_vege`), `main_veggie` (string en minuscules), `veggie_level` (`1` | `2` | `3`), `starch_type` (`pates` | `riz` | `pommes_de_terre` | `legumineuses` | `pain_pate` | `semoule_cereales` | `aucun`), `richness` (`leger` | `equilibre` | `gourmand`), `is_quick` (boolean), `leftover_friendly` (boolean), `kid_friendly` (boolean), `season` (`toute_saison` | `printemps_ete` | `automne_hiver`), `frequency` (`favori` | `normal` | `occasionnel`), `notes` (`""`).

---

## Essai rapide avec Docker

```bash
git clone https://github.com/Daviddb35/Menu-maison.git
cd Menu-maison
docker compose up -d --build
```

L'application est ensuite accessible sur `http://localhost:8080`.

---

## Déploiement sur Proxmox LXC avec Dockge

1. **Copier le dossier du projet** sur votre LXC Proxmox dans le répertoire des stacks Dockge (par exemple `/opt/stacks/menu-maison`).
2. **Ouvrir Dockge** dans votre navigateur (`http://<IP-DE-VOTRE-LXC>:5001`).
3. Dockge détecte automatiquement le stack `menu-maison` (ou cliquez sur **+ Compose** et pointez vers `compose.yaml`).
4. Cliquer sur **Deploy** (Docker va compiler l'interface React et installer Python/OR-Tools la première fois, cela prend ~1 à 2 minutes).
5. Accéder à l'application depuis n'importe quel appareil du réseau local :
   ```
   http://<IP-DE-VOTRE-LXC>:8080
   ```
6. **Sur téléphone (PWA)** : ouvrez l'URL dans Chrome ou Safari puis sélectionnez *« Ajouter à l'écran d'accueil »* pour l'utiliser comme une application.

### Sauvegarde

Toutes les données (plats, plannings, historique et réglages) sont stockées dans un seul fichier SQLite persistant :
```
./data/menu_maison.db
```
Il est automatiquement sauvegardé avec vos snapshots/backups Proxmox.

---

## Intégration Mealie (optionnel)

Le fichier `compose.yaml` inclut également le service **Mealie** (`ghcr.io/mealie-recipes/mealie:latest`) sur le port `9925`. Menu Maison reste **100 % autonome** : si Mealie est désactivé, éteint ou injoignable, le planificateur, les photos Marmiton/CuisineAZ et la liste de courses intégrée continuent de fonctionner normalement.

1. Après le déploiement dans Dockge, ouvrez Mealie sur `http://<IP-DE-VOTRE-LXC>:9925`.
2. Connectez-vous avec les identifiants par défaut au premier démarrage : `changeme@example.com` / `MyPassword`, puis changez immédiatement le mot de passe.
3. Dans votre profil utilisateur Mealie, créez un **API Token** longue durée.
4. Dans **Menu Maison → Réglages → Intégration Mealie**, activez l'intégration, renseignez l'URL publique (`http://<IP-DE-VOTRE-LXC>:9925`) et votre token API, puis cliquez sur **Tester la connexion**.
5. Vous pouvez ensuite auto-lier vos plats existants, exporter vos plats vers Mealie, importer des recettes depuis Mealie, afficher les photos Mealie et pousser vos plannings/courses vers Mealie.

*(Les données Mealie sont stockées dans `./mealie-data`.)*

---

## Développement local

### Backend (FastAPI)

```bash
cd backend
python -m venv .venv
# Windows PowerShell : .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

L'interface de développement est accessible sur `http://localhost:5173` (avec proxy `/api` vers `:8000`).
