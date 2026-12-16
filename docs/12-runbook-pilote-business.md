# Runbook du pilote BUSINESS multisite

## Objectif

Valider que des petites équipes immobilières peuvent consolider un portefeuille,
prendre une décision et suivre une opération sans assistance technique ni
tableur parallèle systématique.

Le pilote se déroule sur la Preview sandbox validée, avec Stripe en mode test,
des comptes dédiés et des données fictives ou anonymisées.

## Échantillon

- 3 à 5 utilisateurs professionnels ;
- au moins 2 organisations de test ;
- au moins 2 sites et 5 biens synthétiques par organisation ;
- un responsable métier, un opérateur et, si possible, un lecteur par
  organisation ;
- aucun secret, document client ou identifiant directement réutilisable.

## Parcours observé

Chaque utilisateur exécute, sans démonstration préalable :

1. créer ou rejoindre une organisation ;
2. créer deux sites et importer ou saisir cinq biens ;
3. ajouter des dépenses, contrats et une intervention de maintenance ;
4. consulter le cockpit puis comparer les sites ;
5. ouvrir une recommandation et expliquer sa décision ;
6. assigner ou clôturer une opération ;
7. exporter un résultat ;
8. se déconnecter puis revenir après expiration de session ;
9. vérifier qu'un autre site ou une autre organisation reste inaccessible.

L'animateur n'aide qu'après 3 minutes de blocage et note précisément la cause
de l'intervention.

## Mesures

| Mesure | Cible de sortie |
| --- | --- |
| Temps jusqu'au premier bien | Médiane < 10 min |
| Temps jusqu'au premier dashboard | Médiane < 15 min |
| Temps jusqu'au premier export | Médiane < 20 min |
| Parcours initial terminé sans aide | >= 80 % |
| Recommandations ouvertes puis traitées | >= 50 % |
| Tâches clôturées avec responsable | >= 80 % |
| Retour sous 7 jours | >= 60 % |
| Erreurs API sur parcours critique | < 1 % |
| Fuite inter-tenant | 0 |

## Journal d'une session

Pour chaque utilisateur, conserver uniquement :

- identifiant pseudonyme ;
- rôle et organisation de test ;
- durée par étape ;
- succès, blocage ou aide nécessaire ;
- sévérité et description courte de chaque irritant ;
- décision prise ou action réalisée.

Ne pas conserver de capture contenant une donnée personnelle, un token ou un
document métier.

## Triage

- **Bloquant** : sécurité, perte de données, paiement incorrect, impossibilité
  de terminer le parcours ; arrêt et correction avant nouvelle session.
- **Majeur** : fonctionnalité centrale inutilisable sans aide ; correction
  avant la vague suivante.
- **Mineur** : friction ou libellé ambigu ; regroupement et priorisation P1/P2.

Chaque anomalie doit comporter le commit, l'environnement, le rôle de test,
l'étape, le résultat attendu, le résultat observé et un `X-Request-ID` si
disponible.

## Revue de fin de vague

À la fin de chaque vague, exporter le rapport de préproduction, les métriques
agrégées et le journal anonymisé des anomalies. La décision est :

- **continuer** si les cibles sont atteintes et aucun bloquant n'existe ;
- **corriger puis rejouer** si une cible produit ou UX échoue ;
- **stopper** en cas de fuite, perte de données, secret exposé ou problème de
  paiement.

Le passage aux données réelles et à Stripe Live reste exclu de ce pilote.

Le format de mesure et la procédure d'incident sont détaillés dans
`docs/13-mesure-et-support-pilote.md`.
