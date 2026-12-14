# Architecture technique

## Vue logique
Navigateur → React/Vite → API FastAPI → couche métier → SQLAlchemy → PostgreSQL.

## Domaines à séparer dans le code
- Identity & Access
- Organizations & Tenancy
- Property Management
- Expense Management
- Contracts
- Calculation Engine
- Alerts & Recommendations
- Documents
- Billing
- Reporting

## Décision de départ
Monolithe modulaire. Ne pas introduire des microservices avant que la charge, les équipes ou les contraintes d'isolation ne le justifient.

## Multi-tenant
Le modèle actuel est un prototype mono-espace : il ne constitue PAS une isolation multi-tenant sécurisée. Avant tout pilote réel, ajouter tenant_id/organization_id sur toutes les données métier, imposer le filtrage côté serveur, écrire des tests négatifs d'accès inter-tenant et envisager PostgreSQL Row Level Security.

## Environnements
- local
- test
- staging
- production

## Migrations
Le starter crée les tables au démarrage pour faciliter la démonstration. Remplacer ce mécanisme par Alembic avant les premiers environnements persistants.
