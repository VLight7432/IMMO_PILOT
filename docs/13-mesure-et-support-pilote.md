# Mesure et support du pilote

## Identifiant de session

Chaque session reçoit un identifiant pseudonyme de forme `PILOT-YYYYMMDD-XX`.
Il ne doit contenir ni nom, ni e-mail, ni identifiant Auth0, ni identifiant
Stripe.

## Événements à mesurer

| Événement | Données minimales |
| --- | --- |
| `pilot_started` | session, rôle, organisation synthétique, timestamp |
| `first_property_created` | session, durée depuis le début |
| `first_dashboard_viewed` | session, durée depuis le début |
| `first_site_comparison` | session, nombre de sites |
| `recommendation_decided` | session, décision `accepted/rejected/deferred` |
| `task_completed` | session, catégorie, durée de résolution |
| `first_export` | session, format, durée depuis le début |
| `pilot_blocked` | session, étape, sévérité, request ID |
| `pilot_completed` | session, durée totale, aide nécessaire |

Les événements sont collectés dans un fichier local chiffré ou un outil de
test isolé. Ils ne doivent pas être envoyés dans la base de production avant
validation RGPD et information des participants.

## Tableau de suivi hebdomadaire

Le responsable du pilote calcule chaque semaine :

- nombre de sessions démarrées et terminées ;
- médianes et p90 des temps d'activation ;
- taux de parcours sans aide ;
- taux de retour à 7 jours ;
- tâches créées, assignées et clôturées ;
- recommandations traitées ;
- exports réalisés ;
- erreurs API par endpoint et p95 ;
- incidents par sévérité ;
- coût Supabase/Vercel observé.

Les résultats sont agrégés par vague, jamais par personne.

## Support pendant une session

1. Le participant décrit le blocage sans transmettre de donnée métier.
2. L'animateur note l'étape, le navigateur, l'heure et le `X-Request-ID`.
3. Le participant ne partage jamais son mot de passe, token, URL signée ou
   document.
4. L'animateur classe l'incident et décide si la session continue.
5. Toute correction est rejouée avec une nouvelle session synthétique.

## Procédure incident

- **Sécurité ou fuite** : arrêter la vague, révoquer les sessions concernées,
  préserver les logs minimaux, prévenir le responsable technique.
- **Paiement** : désactiver le webhook sandbox si nécessaire, conserver
  l'identifiant d'événement Stripe, vérifier l'idempotence et ne jamais passer
  en Live pour contourner l'erreur.
- **Données** : arrêter les imports, isoler la base de test et lancer le drill
  de restauration avant toute reprise.
- **Disponibilité** : joindre le rapport de préproduction, les timestamps et
  les request IDs au ticket.

La clôture d'un incident exige une cause, une correction, un test de non-
régression et une décision explicite de reprise.
