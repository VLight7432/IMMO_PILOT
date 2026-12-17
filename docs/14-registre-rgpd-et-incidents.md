# Registre RGPD et réponse aux incidents

Ce document structure la préparation du pilote. Il ne constitue pas une
certification juridique et doit être relu par le responsable du traitement et
un conseil compétent avant toute donnée personnelle réelle.

## Registre simplifié des traitements

| Traitement | Données | Finalité | Accès | Conservation pilote |
| --- | --- | --- | --- | --- |
| Compte et authentification | Identifiant Auth0, email, journaux de session | Authentifier et sécuriser l’accès | Utilisateur, administrateurs habilités | Durée du compte puis suppression vérifiée |
| Organisation et portefeuille | Sites, biens, baux, locataires, montants | Piloter un portefeuille immobilier | Membres de l’organisation selon leur périmètre | Durée du pilote puis export ou suppression |
| Opérations | Demandes, interventions, responsables, commentaires | Suivre les actions et leur historique | Membres autorisés, selon le site | Durée du pilote et durée d’audit définie avant le réel |
| Documents et imports | Fichiers importés, pièces et métadonnées | Importer et justifier les données | Membres autorisés | Suppression après validation ou fin du pilote |
| Facturation sandbox | Identifiant Stripe et événements techniques | Tester l’abonnement et les webhooks | Administrateurs, journal technique | Durée technique minimale, sans donnée bancaire |

Avant le pilote, compléter pour chaque traitement : responsable, sous-traitants,
base juridique, catégories de personnes, transferts éventuels, durée exacte,
mesures de sécurité et procédure d’exercice des droits.

## Droits et demandes

1. Vérifier l’identité du demandeur sans demander de secret dans un ticket.
2. Enregistrer la demande, sa date, son périmètre et son responsable.
3. Exporter les données applicables dans un format exploitable.
4. Corriger ou supprimer selon les obligations de conservation et les relations
   nécessaires à l’intégrité de l’audit.
5. Journaliser la décision, les éléments remis et la date de clôture.

Les demandes du pilote doivent utiliser uniquement des données synthétiques ou
anonymisées tant que la procédure n’a pas été testée de bout en bout.

## Réponse aux incidents

### Triage initial

- **P0** : fuite inter-organisation, secret exposé, accès administrateur indu,
  suppression ou indisponibilité massive.
- **P1** : erreur d’autorisation limitée, webhook ou job de stockage en échec,
  perte de données récupérable.
- **P2** : anomalie isolée sans accès indu ni perte confirmée.

Pour chaque signal, conserver l’heure UTC, le `X-Request-ID`, l’organisation
concernée, la ressource, les journaux utiles et les actions déjà réalisées.
Ne pas copier de données personnelles dans les tickets ou les messages de
diagnostic.

### Séquence de traitement

1. Accuser réception et nommer un responsable incident.
2. Contenir : révoquer les sessions ou secrets concernés, désactiver le job ou
   l’intégration fautive, sans détruire les preuves.
3. Évaluer les personnes, données, organisations et périodes touchées.
4. Restaurer ou corriger dans un environnement isolé, puis vérifier l’intégrité.
5. Décider, avec le responsable compétent, des notifications réglementaires et
   contractuelles applicables.
6. Documenter la cause, l’impact, les mesures correctives et le test de clôture.

## Preuves de sortie avant données réelles

- registre complété et responsable nommé ;
- test export/suppression sur un compte synthétique ;
- test d’isolation inter-tenant et revue des journaux ;
- exercice de révocation de session et rotation d’un secret ;
- scénario P0 joué avec décision et chronologie ;
- sauvegarde/restauration PostgreSQL et Storage validée dans un projet isolé ;
- contact d’incident et procédure d’escalade disponibles hors de l’application.

