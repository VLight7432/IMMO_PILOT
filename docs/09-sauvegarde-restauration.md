# Stratégie de sauvegarde et restauration

## Développement local SQLite

La base locale est arrêtée ou placée en lecture seule avant copie. La
sauvegarde doit être datée, chiffrée hors du dépôt et vérifiée par une
restauration sur un fichier temporaire.

```bash
sqlite3 apps/api/immopilot.db ".backup '/secure-backups/immopilot-YYYYMMDD.db'"
sqlite3 /secure-backups/immopilot-YYYYMMDD.db "PRAGMA integrity_check;"
```

La restauration locale se fait uniquement après copie de sécurité de la base
courante, puis avec `alembic upgrade head`.

## Production PostgreSQL/Supabase

- Activer les sauvegardes gérées et le point-in-time recovery du projet.
- Définir une rétention conforme au contrat et aux obligations légales.
- Exporter séparément les objets Supabase Storage, avec chiffrement et contrôle
  d'accès.
- Tester une restauration complète au moins chaque trimestre dans un projet
  isolé.
- Vérifier après restauration : version Alembic, contraintes, RLS, objets
  Storage, secrets de connexion et journaux d'audit.

## Critères d'acceptation

RPO/RTO doivent être définis par l'exploitation. Une sauvegarde n'est
considérée valide que si un échantillon de données et un document peuvent être
restaurés et relus, sans exposer de secret ni de donnée client dans les logs.
