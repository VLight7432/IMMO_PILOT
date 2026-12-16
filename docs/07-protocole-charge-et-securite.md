# Protocole de charge et d'audit de sécurité

## Périmètre

Le protocole couvre l'API FastAPI, l'isolation organisation/site, Auth0 ou les
tokens locaux, les documents et les webhooks Stripe. Il ne remplace pas un
pentest externe.

## Test de charge contrôlé

1. Utiliser uniquement une base et des comptes de test.
2. Démarrer l'API sur un environnement isolé.
3. Exécuter 10 utilisateurs, 20 requêtes par seconde pendant 60 secondes.
4. Répartir les requêtes entre `properties`, `expenses`, `dashboard/summary`,
   `documents` et `audit-logs`.
5. Mesurer p50, p95, p99, taux d'erreur, saturation CPU/mémoire et connexions
   SQL.
6. Arrêter le test si le taux d'erreur dépasse 1 %, si le p95 dépasse 1 seconde
   pendant 5 minutes, ou si la base dépasse sa limite de connexions.

Commande indicative avec Locust :

```bash
locust -f tests/load/locustfile.py \
  --headless -u 10 -r 2 -t 60s \
  --host http://localhost:8001
```

Le dépôt fournit aussi un exécuteur sans dépendance supplémentaire :

```bash
cd apps/api
python scripts/load_test.py \
  --base-url http://127.0.0.1:8001 \
  --token "$LOAD_TEST_TOKEN" \
  --organization-id "$LOAD_TEST_ORGANIZATION_ID" \
  --users 10 --rps 20 --duration 60
```

Le token et l'organisation doivent provenir de `seed_demo_data.py` sur une
base SQLite isolée. Ne jamais utiliser un token de production ou de Preview.

Les tokens et identifiants utilisés par ce test doivent être générés dans
l'environnement de test et ne doivent jamais être commités.

## Contrôles de sécurité automatisés

- Le rapport de préproduction peut être exécuté sans secret :

```bash
cd apps/api
python scripts/preflight_report.py \
  --base-url https://<deployment>.vercel.app \
  --origin https://vlight7432.github.io \
  --require-stripe
```

Le rapport vérifie `/health`, `/ready`, le pré-vol CORS et le rejet d'un
webhook Stripe non signé. Pour ajouter les contrôles authentifiés de base,
fournir `PREFLIGHT_TOKEN` et `PREFLIGHT_ORGANIZATION_ID` dans l'environnement
du test ; ces valeurs ne sont jamais affichées dans le rapport.

- Un utilisateur d'une organisation ne peut lire ou modifier aucune ressource
  d'une autre organisation.
- Un membre limité au site A ne voit ni les biens ni les agrégats du site B.
- Un rôle lecteur ne peut pas créer, modifier, importer, exporter ou supprimer.
- Un document dont la signature ne correspond pas au MIME est rejeté.
- En production, un antivirus absent ou indisponible bloque l'upload.
- Un webhook Stripe sans signature valide est rejeté.
- Les tokens de réinitialisation ne sont jamais renvoyés par défaut.
- Les opérations privilégiées créent un événement d'audit.

## Critères de sortie

Le test est accepté lorsque tous les contrôles ci-dessus passent, qu'aucune
fuite inter-tenant n'est observée dans les logs, et que les métriques de charge
restent sous les seuils définis par l'équipe d'exploitation.

La décision globale du pilote suit les critères détaillés dans
`docs/08-criteres-pilote-go-no-go.md`.
