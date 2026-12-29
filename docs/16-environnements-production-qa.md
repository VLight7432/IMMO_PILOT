# Environnements production et QA

## Règle d'alignement

Un frontend et son API doivent utiliser le même projet Supabase. Ne jamais
utiliser un token Supabase QA avec l'API production.

| Environnement | Frontend | API | Supabase |
| --- | --- | --- | --- |
| Production | GitHub Pages | `https://immo-pilot-ten.vercel.app` | projet production |
| QA | preview/local | `https://immo-pilot-qa-api.vercel.app` | `lhlzidjfbsmijpohwklg` |

## Production

Les variables GitHub Pages sont configurées dans l'environnement GitHub
`github-pages` :

```text
VITE_API_URL=https://immo-pilot-ten.vercel.app
VITE_SUPABASE_URL=https://<production-project-ref>.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=<production-publishable-key>
```

Utiliser uniquement des comptes créés dans le projet Supabase production.

## QA

Le déploiement API QA `https://immo-pilot-qa-api.vercel.app` est créé. Il doit
recevoir les variables serveur du projet `lhlzidjfbsmijpohwklg` :

```text
APP_ENV=qa
SUPABASE_URL=https://lhlzidjfbsmijpohwklg.supabase.co
SUPABASE_PUBLISHABLE_KEY=<qa-publishable-key>
SUPABASE_SERVICE_ROLE_KEY=<qa-service-role-key>
SUPABASE_DB_URL=<qa-database-connection>
```

Pour l’API serverless Vercel, utiliser la connexion Supavisor Transaction sur
le port `6543`. Le pooler Session (`5432`) est réservé aux processus
persistants et peut atteindre rapidement sa limite de clients avec plusieurs
instances serverless.

Ne jamais publier les clés `SUPABASE_SERVICE_ROLE_KEY` ou de base de données
dans le frontend.

Copier ensuite `apps/web/.env.e2e.example` vers `.env.e2e` et renseigner :

```text
VITE_API_URL=https://immo-pilot-qa-api.vercel.app
VITE_SUPABASE_URL=https://lhlzidjfbsmijpohwklg.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=<qa-publishable-key>
E2E_TEST_EMAIL=immo-pilot-e2e@gmail.com
E2E_TEST_PASSWORD=<qa-test-password>
```

Lancer la validation QA :

```bash
cd apps/web
npx playwright test --config=playwright.auth.config.ts
```

Production et QA peuvent être ouverts simultanément dans deux onglets ou
profils navigateur, car leurs origines et leurs sessions Supabase sont
distinctes.

## Contrôles avant validation

- vérifier que `VITE_API_URL` désigne l’API du même environnement ;
- vérifier que le compte de test existe dans le projet Supabase QA ;
- garder le bucket QA privé et utiliser uniquement des fichiers fictifs ;
- ne jamais copier `.env.e2e` ou une clé serveur dans Git ;
- ne pas utiliser le compte QA sur GitHub Pages production.
