# AniNote

AniNote est un carnet de recherche personnel sur l’animation japonaise. Il permet de regrouper plusieurs œuvres d’une franchise dans un dossier, de documenter chaque œuvre et de retrouver les contributions d’une personne à travers ses crédits et les notes qui lui sont associées.

- **Dossiers** — recherche dans le catalogue AniList, sélection des œuvres d’une franchise et suivi de l’avancement de leur documentation.
- **Documentation** — liens avec aperçu, suivi de lecture et notes enrichies avec annotations.
- **Staff** — fiches, notes et crédits par œuvre, par épisode ou par séquence.

## Installation locale sur Windows

### Prérequis

- [Git pour Windows](https://git-scm.com/install/windows)
- [Node.js 24 avec npm](https://nodejs.org/en/download)
- [uv](https://docs.astral.sh/uv/getting-started/installation/) pour gérer Python 3.12 et les dépendances du backend
- Une connexion Internet pour installer les dépendances et rechercher des œuvres sur AniList

Le démarrage local ne demande aucun compte AniList, service de sauvegarde cloud ou réglage Capture Inbox.

### 1. Récupérer le dépôt

Dans PowerShell, place-toi dans le dossier où tu veux installer AniNote. Copie l’URL de clonage du dépôt et colle-la lorsque la commande la demande.

```powershell
$repoUrl = Read-Host "URL de clonage du dépôt AniNote"
git clone $repoUrl AniNote
Set-Location AniNote
```

### 2. Installer les dépendances

Depuis la racine du dépôt, dans le même terminal.

```powershell
uv python install 3.12
uv sync --project backend --locked
npm.cmd --prefix frontend ci
Copy-Item frontend/.env.example frontend/.env.local
```

La dernière commande initialise la configuration du frontend. Elle s’exécute une seule fois, lors de la première installation.

### 3. Lancer l’API

Depuis la **racine du dépôt**, laisse ce premier terminal ouvert.

```powershell
uv run --project backend --locked uvicorn aninote.main:app --host 127.0.0.1 --port 8000
```

Ouvre [l’état de l’API](http://127.0.0.1:8000/health). La réponse attendue est `{"status":"ok"}`. La [documentation interactive de l’API](http://127.0.0.1:8000/docs) permet de consulter les routes.

### 4. Lancer l’interface

Ouvre un second terminal PowerShell à la racine du dépôt et lance la commande suivante.

```powershell
npm.cmd --prefix frontend run dev
```

Ouvre [AniNote](http://127.0.0.1:3000), puis clique sur **Voir et créer mes dossiers**. Dans **Dossiers**, recherche une œuvre, ouvre un résultat et choisis les entrées à inclure dans ton premier dossier. La galerie commence à se remplir après la première création.

Pour arrêter les serveurs, appuie sur `Ctrl+C` dans chaque terminal. Pour les relancer, reprends les étapes 3 et 4.

Si le démarrage indique qu’un port est déjà utilisé, ferme le service qui occupe le port `8000` pour l’API ou le port `3000` pour l’interface, puis relance la commande correspondante.

## Données locales

FastAPI crée `data/aninote.sqlite3` lors du premier accès à la bibliothèque. Les couvertures importées sont stockées sous `data/dossier-covers/` et le cache AniList utilise `data/anilist-cache.sqlite3`. Ces fichiers sont ignorés par Git.

Le chemin des données est relatif au dossier de lancement du backend. Lance donc toujours l’API depuis la racine du dépôt pour retrouver la même bibliothèque après redémarrage.

## Essayer la bibliothèque de démonstration

Après l’installation, lance cette commande une seule fois depuis la racine du dépôt.

```powershell
uv run --project backend --locked python backend/scripts/seed_demo.py
```

Le script génère trois dossiers fictifs, leurs couvertures, des sources lues et non lues, une note annotée et des crédits staff. Il fonctionne sans appeler AniList et refuse de réutiliser un dossier de démonstration existant, pour conserver les modifications que tu y as faites.

Arrête l’API si elle tourne déjà. Depuis la racine du dépôt, lance-la dans le dossier de démonstration dans un terminal où Capture Inbox est désactivée.

```powershell
Push-Location data/demo
try {
    uv run --project ../../backend --locked uvicorn aninote.main:app --host 127.0.0.1 --port 8000
} finally {
    Pop-Location
}
```

Lance l’interface comme à l’étape 4 et ouvre [la galerie](http://127.0.0.1:3000/dossiers). Commence par **Les Veilleurs de brume**, onglet **Les Veilleurs de brume — Saison 2**, pour voir les crédits par épisode et la note associée à une source. La fiche de **Lou Ardent** réunit ses contributions dans deux dossiers.

Dans ce mode, la base, le cache AniList et les couvertures sont sous `data/demo/data/`. Pour retrouver ta bibliothèque personnelle, arrête l’API de démonstration et relance-la depuis la racine du dépôt, comme à l’étape 3.

## Connexion AniList (facultative, Windows)

Dans les paramètres développeur de ton compte AniList, crée une application et renseigne exactement cette URL de retour.

```text
http://127.0.0.1:3000/api/anilist/account/callback
```

Définis `ANINOTE_ANILIST_CLIENT_ID` et `ANINOTE_ANILIST_CLIENT_SECRET` dans l’environnement du **backend**. Pour que le lanceur automatique du Bureau les retrouve également, tu peux les ajouter aux variables d’environnement de ton utilisateur Windows, puis rouvrir ta session Windows. Conserve le secret sur ton PC et garde le fichier `frontend/.env.local` réservé aux réglages publics du frontend.

Redémarre l’API, ouvre AniNote à l’adresse `http://127.0.0.1:3000`, puis clique sur **Dossiers → Import AniList → Connecter AniList**. L’autorisation se donne directement sur AniList.

Le jeton est chiffré par Windows dans `data/anilist-session.dpapi`. Le fichier est ignoré par Git et exclu des archives de sauvegarde AniNote. Tu restes connecté dans le même navigateur et avec le même compte Windows, tant que le cookie et le jeton sont valides. Sur un autre PC ou après la suppression des cookies, reconnecte ton compte. **Déconnecter AniList** efface la session locale.

## Structure du projet

- `frontend/` contient l’interface Next.js, React et TypeScript.
- `backend/` contient l’API FastAPI, les accès à AniList et le stockage SQLite.
- `frontend/openapi.json` décrit le contrat de l’API utilisé pour générer les types du client frontend.

## Vérifications

Exécute ces commandes depuis la racine du dépôt après installation.

```powershell
uv run --project backend --locked python -m unittest discover -s backend/tests
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
```
