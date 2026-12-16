# IMMO-PILOT — Cadrage fonctionnel MVP

## Objectif
Construire un Core partagé dont le premier parcours commercial est BUSINESS
multisite, puis décliner les expériences complémentaires :
- PUBLIC : pilotage du patrimoine public.
- BUSINESS : pilotage immobilier multisite.
- HOME : budget et patrimoine immobilier personnel.
- AGENCY : extension CRM et workflows pour les équipes immobilières.

La différenciation porte sur la consolidation multisite, les décisions
explicables et les workflows d'équipe, pas sur le prix de la gestion locative.

## Parcours MVP
1. L'utilisateur ouvre l'interface correspondant à sa marque.
2. Il consulte son tableau de bord.
3. Il crée ou importe ses biens.
4. Il saisit ou importe ses dépenses.
5. Il consulte les coûts et indicateurs.
6. Il consulte les biens et dépenses par période.
7. Il exporte les résultats.

## Périmètre technique livré dans ce starter
- API FastAPI.
- Modèles Property et Expense.
- Filtrage des biens par marque.
- Création et consultation des biens.
- Création et consultation des dépenses.
- Résumé du tableau de bord.
- Interface React de démonstration des trois marques.

## Hors périmètre actuel
Authentification réelle, gestion multi-tenant sécurisée, rôles avancés, contrats, documents, import Excel/CSV, IA, abonnements, paiement, audit complet et localisation avancée.

## Règles métier à valider
- Les dépenses doivent être agrégées par devise, sans additionner des devises différentes.
- Les périodes de calcul doivent être explicites.
- Le coût au m² doit préciser la surface de référence.
- Le capital remboursé d'un crédit HOME est séparé des charges.
- Une économie affichée est une estimation documentée et non une promesse.
