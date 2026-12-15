# IMMO-PILOT — Starter MVP

Monorepo de démarrage pour IMMO-PILOT PUBLIC, BUSINESS, HOME et AGENCY.

## Contenu
- `apps/api` : API Python / FastAPI, SQLAlchemy, PostgreSQL (SQLite possible en local).
- `apps/web` : interface React / TypeScript / Vite avec sélection des quatre marques.
- `infra` : Docker Compose pour PostgreSQL et l'API.
- `docs` : cadrage fonctionnel, architecture, sécurité et feuille de route.

> Ce dépôt reste un socle MVP de développement. L’authentification et l’isolation organisationnelle
> sont présentes pour le développement, mais doivent encore faire l’objet d’un durcissement, de tests
> de sécurité et d’une validation réglementaire avant toute donnée réelle.
> Ne pas y importer de données personnelles ou confidentielles avant durcissement et audit.

## Prérequis
- Python 3.11+
- Node.js 20+
- npm
- Docker Desktop (facultatif, recommandé pour PostgreSQL)

## Démarrage rapide — API
```bash
cd apps/api
python -m venv .venv
# Windows PowerShell : .venv\Scripts\Activate.ps1
# macOS/Linux : source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```
Documentation API : http://localhost:8000/docs

### Démo synthétique et benchmark local

Le jeu de données de démonstration est entièrement synthétique (aucune archive
d'agence privée ou donnée personnelle réelle). Depuis `apps/api` :

```bash
python scripts/seed_demo_data.py --size small
# ou --size large pour un volume plus représentatif
python scripts/seed_demo_data.py --size small --output ./demo.sqlite --reset
python scripts/benchmark_api.py --organization-id <id> --token <token> --iterations 20
# profil de charge plus long (avec un seed --size large)
python scripts/benchmark_api.py --organization-id <id> --token <token> --volume large
```

Le seed est déterministe et sans doublon : une organisation existante est
simplement rapportée ; ajouter `--reset` pour la recréer. Le benchmark cible
une API locale déjà démarrée et affiche, par endpoint, le nombre de requêtes,
les statuts, p50 et p95 en millisecondes. Les identifiants imprimés sont
réservés à cette démo locale et ne doivent pas être réutilisés ailleurs.
Une future fixture pourra référencer des données publiques DVF sous licence ;
ce workflow n'en copie aucune.

Avec `--output`, le script crée une base SQLite autonome (`.db`, `.sqlite` ou
`.sqlite3`) et affiche un résumé JSON avec son chemin et les compteurs créés.
`--reset` recrée le fichier s'il existe. Le fichier exporté contient uniquement
des données synthétiques et ne modifie jamais la base configurée par
`DATABASE_URL`.

### Référentiel public DVF (AGENCY)

Les comparables DVF s'importent localement, sans appel réseau par défaut :

```bash
cd apps/api
python scripts/import_dvf_reference.py --input /chemin/dvf.csv \
  --organization-id 1 --property-id 2 --millesime 2025 --city Lyon --limit 100
```

Le fichier officiel doit être téléchargé séparément depuis le jeu
[Demandes de valeurs foncières (DVF)](https://www.data.gouv.fr/fr/datasets/demandes-de-valeurs-foncieres/)
(Licence Ouverte 2.0). `--source-url` existe uniquement comme opt-in explicite.
Les lignes importées sont agrégées (date, commune, surface, prix, type) et
attribuées à `DVF public`; elles n'embarquent ni adresse ni donnée personnelle.
Ne pas réidentifier les personnes et ne pas indexer ces données. Les lignes
DVF complètent les données de démonstration synthétiques, sans les remplacer.

Pour une base existante, appliquer les migrations :
```bash
alembic upgrade head
```

Par défaut, l'API utilise SQLite pour simplifier le démarrage local. Pour PostgreSQL,
définir `DATABASE_URL` dans `apps/api/.env`.

### Supabase

Le projet Supabase local est initialisé dans `supabase/` et lié au projet
`ttkcvdpflkihvcojlgmh`. La migration `supabase/migrations/*_immopilot_core.sql`
crée le schéma PostgreSQL et active la RLS sur les tables métier. Le backend FastAPI
se connecte à PostgreSQL via `SUPABASE_DB_URL` (ou `DATABASE_URL`). Pour un
déploiement serverless comme Vercel, utiliser de préférence la connexion
Supavisor `transaction` (port 6543) ; le pool SQLAlchemy est limité à une
connexion par instance pour éviter d'épuiser les connexions Supabase.

Copier les variables de `apps/api/.env.example` dans `apps/api/.env` et renseigner
les valeurs depuis le tableau de bord Supabase. Les clés `SUPABASE_SERVICE_ROLE_KEY`
et les mots de passe PostgreSQL restent strictement côté serveur. Les migrations
distantes nécessitent `SUPABASE_DB_PASSWORD` dans l'environnement de la CLI :

```bash
export SUPABASE_DB_PASSWORD='mot-de-passe-du-projet'
supabase db push --linked
```

Le backend utilise encore son authentification applicative actuelle ; la migration
vers Supabase Auth doit être réalisée séparément avant d'exposer directement les
tables à un client navigateur.

## Démarrage rapide — Frontend
Dans un autre terminal :
```bash
cd apps/web
npm install
cp .env.example .env
npm run dev
```
Interface : http://localhost:5173

## Démarrage avec Docker
Depuis la racine :
```bash
export POSTGRES_PASSWORD='mot-de-passe-local-unique'
docker compose -f infra/docker-compose.yml up --build
```
API : http://localhost:8000  
Frontend : à lancer séparément avec `npm install && npm run dev` dans `apps/web`.

L'image API applique les migrations Alembic avant de démarrer. En production,
fournir explicitement les variables de base de données, d'authentification,
stockage privé, antivirus et sauvegarde/restauration ; l'API refuse de démarrer
si cette configuration est incomplète.

## Endpoints MVP
- `GET /health`
- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/password-reset/request`
- `POST /api/v1/auth/password-reset/confirm`
- `GET /api/v1/auth/me`
- `GET /api/v1/organizations`
- `GET /api/v1/properties`
- `POST /api/v1/properties`
- `PATCH /api/v1/properties/{id}`
- `GET /api/v1/expenses`
- `POST /api/v1/expenses`
- `PATCH /api/v1/expenses/{id}`
- `GET /api/v1/contracts`
- `GET /api/v1/dashboard/summary`
- `GET /api/v1/alerts`
- `GET /api/v1/documents`
- `POST /api/v1/documents`
- `GET /api/v1/subscriptions/current`
- `GET /api/v1/recommendations`
- `POST /api/v1/imports/{properties|expenses}`
- `GET /api/v1/exports/{properties|expenses}.{csv|xlsx|pdf}`

### Produit AGENCY

Le produit AGENCY ajoute un CRM immobilier multi-tenant réservé aux organisations
de marque `AGENCY` :
- `GET|POST /api/v1/agency/contacts`
- `GET|POST /api/v1/agency/opportunities`
- `GET|POST /api/v1/agency/mandates`
- `GET|POST|PATCH /api/v1/agency/tasks`
- `GET|POST|PATCH /api/v1/agency/compliance-checks`
- `GET /api/v1/agency/dashboard`

Les mises à jour utilisent les mêmes chemins en `PATCH` avec l'identifiant de la
ressource. La migration Alembic `1f7c2d9a4e10_agency_crm` et la migration Supabase
`agency_crm` créent les tables correspondantes avec isolation par organisation.

Les contrôles de conformité sont rattachés aux mandats et historisés dans les
événements métier (`/api/v1/domain-events`). Les événements sont consultables
par les administrateurs, filtrables par type de ressource et organisation.

Les limites de l'offre sont contrôlées côté serveur lors de la création des biens
et des tâches commerciales. Les intégrations et prérequis opérationnels sont
consultables par organisation via `GET /api/v1/operations/readiness`, sans exposer
de secret.

## Configuration
Voir `apps/api/.env.example` et `apps/web/.env.example`.

La checklist de complétude des biens est disponible via
`GET /api/v1/properties/{id}/completeness`. Elle est consultative même lorsque
`PROPERTY_COMPLETENESS_ENABLED=false` (valeur par défaut) : la création et la
mise à jour conservent leurs payloads partiels actuels. Le flag est réservé à
une future activation des contrôles de complétude et aucun écran ne dépend
encore de cet endpoint.

L'OCR des PDF numérisés reste désactivé par défaut (`OCR_ADAPTER=none`).
Pour activer Tesseract localement, définir `OCR_ADAPTER=tesseract` et un
chemin absolu dans `TESSERACT_EXECUTABLE`. Les PDF sont rasterisés en mémoire
avant traitement, avec un délai maximal configurable. Sans moteur approuvé,
l'import retourne `ocr_required=true`.

## Structure
```text
IMMO-PILOT/
├── apps/
│   ├── api/
│   │   ├── app/
│   │   │   ├── routers/
│   │   │   ├── models.py
│   │   │   ├── schemas.py
│   │   │   ├── database.py
│   │   │   └── main.py
│   │   └── requirements.txt
│   └── web/
│       ├── src/
│       ├── package.json
│       └── vite.config.ts
├── docs/
└── infra/
```

## Contrôles et étapes restantes avant production

Déjà en place dans le socle actuel :
- sessions API expirables et révocables, MFA et validation des comptes externes ;
- isolation organisation/site côté API et contraintes composites en base ;
- rate limiting partagé, purge des buckets et réponses `Retry-After` ;
- suppression logique des documents avec file de nettoyage Storage relançable ;
- endpoints `/health` et `/ready`, identifiants `X-Request-ID` et logs HTTP ;
- tests API, migration SQLite/PostgreSQL, build frontend et smoke test Playwright CI.

Avant l'ouverture à des données réelles :
1. Tester les sauvegardes et restaurations Supabase sur un environnement séparé.
2. Exécuter un test de charge sur les dashboards, exports et imports volumineux.
3. Ajouter les tests d'isolation par rôle/site sur chaque nouveau module.
4. Configurer une métrique et une alerte sur `/ready`, les 401/429/503 et le nettoyage Storage.
5. Finaliser l'analyse RGPD, l'accessibilité et les obligations propres à chaque marché.

Les documents doivent utiliser un bucket Supabase Storage privé en production ;
le stockage local reste réservé au développement. Les abonnements exposés par
l'API restent un état métier local tant qu'aucun prestataire de paiement n'est
intégré.
