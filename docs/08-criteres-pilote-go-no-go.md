# Critères de sortie du pilote sandbox

Ce document définit les conditions minimales avant d'inviter des utilisateurs
externes. Le pilote utilise uniquement des comptes de test et des données
anonymisées ; Stripe reste en mode test.

## Go obligatoire

| Domaine | Critère vérifiable |
| --- | --- |
| Build | CI verte, migrations SQLite et PostgreSQL validées, build frontend réussi |
| Préproduction | `preflight_report.py` retourne `overall_ready: true` sur la Preview ciblée |
| Authentification | Inscription, connexion, expiration de session, logout et reset testés |
| Isolation | Aucun accès inter-organisation ni inter-site dans les listes, détails et agrégats |
| Autorisations | Un lecteur ne peut pas créer, modifier, importer, exporter ou supprimer |
| Paiement | Checkout sandbox, webhook signé, signature invalide et doublon d'événement testés |
| Données | Import/export, suppression documentaire et restauration de sauvegarde vérifiés |
| Observabilité | `X-Request-ID`, logs d'erreur, alertes et procédure d'incident disponibles |
| Protection | Pas de secret dans le frontend, CORS limité, SSO Preview et données réelles désactivés |

Un seul échec de ces critères bloque le pilote.

## Seuils opérationnels

- Au moins 3 utilisateurs de test et au plus 5 pendant la première vague.
- Au moins 2 organisations de test et 2 sites par organisation.
- 20 parcours critiques exécutés par utilisateur : création, consultation,
  modification, export, document et abonnement sandbox.
- Taux d'erreur inférieur à 1 % sur le test de charge contrôlé.
- p95 inférieur à 1 seconde sur les endpoints métier ciblés.
- Aucun incident de fuite inter-tenant, perte de données ou double mutation de
  paiement.
- Toute anomalie bloquante est corrigée et rejouée avant la décision finale.

## No-go automatique

Le pilote est suspendu si l'un des cas suivants apparaît :

- données réelles ou secrets utilisés dans l'environnement sandbox ;
- accès réussi à une organisation ou un site non autorisé ;
- webhook Stripe accepté sans signature ou événement traité deux fois ;
- restauration non testée ou sauvegarde inexploitable ;
- erreur 5xx répétée, absence de logs corrélables ou impossibilité de contacter
  le responsable d'incident ;
- protection de déploiement modifiée sans validation du responsable technique.

## Preuves à conserver

Pour chaque vague, conserver le commit déployé, le rapport de préproduction, les
résultats CI, le résultat de restauration, les métriques de charge et le journal
des anomalies. Aucun token, mot de passe, contenu documentaire ou donnée
personnelle ne doit figurer dans ces preuves.

Le déroulé détaillé des sessions et les seuils d'activation sont décrits dans
`docs/12-runbook-pilote-business.md`.

## Décision

Le responsable technique signe `GO` uniquement lorsque tous les critères
obligatoires sont verts. Sinon, il signe `NO-GO`, consigne les écarts et fixe une
nouvelle date de revue. Le passage à Stripe Live ou aux données réelles est une
décision séparée, après le pilote sandbox.

## État des preuves au 21 décembre 2026

- Smoke navigateur Chromium : validé (`1 passed`) sur le rendu de l’application.
- Test de charge synthétique : validé, 1 200 requêtes à 20 requêtes/seconde,
  0 erreur, p95 de 8,84 ms sur l’API locale.
- Suite API : validée, 57 tests réussis.
- Parcours navigateur Supabase authentifié : validé avec un compte dédié et un
  projet Supabase isolé.
- Projet isolé `immo-pilot-restore-qa` : schéma appliqué, 47 tables publiques,
  RLS vérifié et bucket privé `documents-test` créé.
- Restauration complète Supabase/PostgreSQL et Storage : non exécutée, faute de
  dump de sauvegarde fourni ; ce point reste bloquant avant un GO de
  restauration.
