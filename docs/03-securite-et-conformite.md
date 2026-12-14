# Sécurité et conformité — exigences de conception

Ce document est un point de départ, pas une attestation de conformité.

## Avant données réelles
- OIDC/OAuth2, MFA et politique de sessions.
- RBAC avec vérification serveur sur chaque ressource.
- Isolation multi-tenant démontrée par tests.
- TLS, chiffrement au repos et gestion de secrets.
- Journal d'audit protégé.
- Sauvegardes chiffrées et tests de restauration.
- Politique de rétention et suppression.
- Analyse des sous-traitants et transferts de données.
- Tests OWASP et revue de code.
- Plan de réponse aux incidents.

## IA
- Ne pas envoyer de données client à un fournisseur sans accord, base juridique et garanties adaptées.
- Calculs financiers déterministes.
- Réponses IA limitées au périmètre autorisé.
- Traçabilité des sources et hypothèses.
- Validation humaine pour toute action engageante.

## Marchés
Faire vérifier les obligations applicables pays par pays : RGPD, exigences secteur public, accessibilité, règles de courtage/intermédiation et réglementation IA.
