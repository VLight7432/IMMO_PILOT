# Diagnostic marché — BUSINESS multisite

## Lecture du marché

Les solutions de gestion locative gagnent par le prix, la simplicité et
l'automatisation administrative. Les suites immobilières plus complètes
gagnent par la profondeur des workflows, la maintenance, la finance, les
intégrations et le reporting. IMMO-PILOT ne doit pas se positionner entre les
deux avec une liste de fonctions générique.

Le segment le plus cohérent est celui des petites et moyennes équipes qui ont
déjà plusieurs sites ou entités, mais pas les moyens ni le besoin d'une suite
enterprise. Leur problème principal est la dispersion des données et des
responsabilités, pas l'absence d'un énième registre de loyers.

## Écarts à combler

| Attente marché | Réponse IMMO-PILOT attendue | Preuve pilote |
| --- | --- | --- |
| Vue portefeuille | Comparaison sites, coûts/m², énergie, occupation et alertes dans un même cockpit | Un responsable produit un arbitrage multisite sans tableur externe |
| Opérations | Demandes, tâches, maintenance, échéances, responsables et statut | Une intervention passe de signalée à clôturée avec historique |
| Parties prenantes | Journal d’échanges avec propriétaire, locataire, assurance et prestataire, prochaine action et statut | Un dossier reste traçable jusqu’à sa résolution sans échange dispersé |
| Décision | Recommandation avec données sources, hypothèses, impact et action suivante | Un utilisateur explique pourquoi il accepte ou refuse une recommandation |
| Collaboration | Rôles, périmètres site, commentaires, audit et notifications | Aucun accès hors périmètre et aucune action critique non attribuée |
| Onboarding | Import guidé, validation des erreurs, détection des doublons et progression | Un portefeuille synthétique est importé sans assistance technique |
| Gestion locative française | Indexation des loyers avec aperçu, date d'effet, arrondi monétaire et historique auditable | Une révision de loyer est calculée puis vérifiée avant application |
| Quittances et échéanciers | Génération mensuelle idempotente des appels de loyer avec échéance et numéro de quittance | Un mois est généré sans doublon et les éléments déjà produits sont signalés |
| Interopérabilité | Exports fiables et API avant les connecteurs lourds | Les données exportées sont réutilisables par la comptabilité |

## Ce qu'il ne faut pas prioriser maintenant

- guerre tarifaire contre les outils de gestion locative ;
- couverture de tous les cas fiscaux ou pays ;
- banque, signature qualifiée et ERP avant la preuve d'usage du Core ;
- fonctionnalités AGENCY avancées sans utilisateurs BUSINESS actifs ;
- IA générative non explicable ou non reliée à une action mesurable.

## Hypothèses à tester pendant le pilote

1. Une équipe multisite consulte d'abord une vue consolidée avant les fiches
   individuelles.
2. Le coût par site et les alertes d'engagement déclenchent plus d'actions que
   les indicateurs descriptifs seuls.
3. La traçabilité de la recommandation est nécessaire pour obtenir la confiance
   d'un responsable immobilier.
4. L'assignation claire d'une tâche réduit davantage le délai de résolution
   qu'une simple notification.
5. Un import guidé est un meilleur déclencheur d'activation qu'une saisie
   manuelle de démonstration.

## Mesures de validation

- temps jusqu'au premier portefeuille importé ;
- nombre de sites comparés dans la première session ;
- taux de recommandations ouvertes puis traitées ;
- délai médian entre création et clôture d'une tâche ;
- part des utilisateurs revenant consulter le cockpit sous 7 jours ;
- nombre d'exports ou décisions réalisés sans retraitement manuel ;
- incidents d'isolation ou d'autorisation : objectif zéro.

## Décision de sortie

Le positionnement est confirmé si 3 à 5 utilisateurs pilotes identifient la
consolidation multisite ou les opérations d'équipe comme bénéfice principal,
réalisent un parcours complet sans tableur parallèle et reviennent utiliser le
cockpit pour une décision réelle sur données anonymisées.

## Cible prioritaire et promesse

### ICP de la première vague

La cible initiale est une petite agence, une foncière familiale ou un
propriétaire professionnel qui :

- pilote au moins 2 sites et 10 à 200 biens ;
- travaille encore avec plusieurs tableurs, boîtes mail ou outils spécialisés ;
- doit répartir les responsabilités entre 2 à 15 personnes ;
- cherche d'abord à réduire les angles morts opérationnels, pas à remplacer
  immédiatement sa comptabilité.

Les propriétaires mono-site et les grandes organisations disposant déjà d'un
ERP ne sont pas la cible de validation initiale. Ils peuvent être adressés
plus tard avec une offre HOME simplifiée ou des intégrations dédiées.

### Promesse testable

> En une vue, une équipe immobilière sait quel site coûte le plus, quelle
> action est en retard, qui en est responsable et quelle décision est
> justifiée par les données.

Cette promesse doit être démontrée par un parcours de 20 minutes : importer un
portefeuille synthétique, comparer deux sites, ouvrir une alerte, assigner une
action et exporter la décision. Toute fonction qui ne contribue pas à ce
parcours reste secondaire dans l'interface pilote.

## Packaging de validation

| Offre de validation | Utilisateur | Valeur à démontrer | Hors périmètre initial |
| --- | --- | --- | --- |
| BUSINESS multisite | Responsable ou équipe de gestion | Consolidation, responsabilités, coûts, alertes et exports | Fiscalité exhaustive, ERP, IA autonome |
| AGENCY extension | Agence déjà validée sur BUSINESS | CRM, mandats, tâches commerciales liées aux biens | Prospection omnicanale complète |
| HOME | Propriétaire mono-site | Simplicité, suivi des dépenses et documents | Priorité commerciale de la première vague |

Le pilote ne doit exposer qu'une offre principale et une extension clairement
marquée. Les modules incomplets ou non connectés à une action doivent être
masqués ou signalés comme expérimentaux.

## Scorecard de décision commerciale

Attribuer à chaque session une note de 0 à 2 sur chaque dimension :

| Dimension | 0 | 1 | 2 |
| --- | --- | --- | --- |
| Activation | abandon avant le premier bien | parcours terminé avec aide | premier portefeuille sans aide |
| Consolidation | aucune comparaison | comparaison partielle | décision multisite exportée |
| Opérations | tâche non suivie | tâche créée | tâche assignée et clôturée |
| Confiance | recommandation incomprise | justification consultée | décision expliquée et acceptée |
| Retour | aucun retour | retour ponctuel | réutilisation sous 7 jours |

Le go produit exige une moyenne d'au moins 7/10 sur trois sessions
professionnelles distinctes, sans incident d'isolation ni perte de données.
Cette note complète les seuils techniques du runbook ; elle ne les remplace
pas.

## Séquence de validation sur 30 jours

1. **Semaine 1 — promesse** : masquer les modules hors parcours, préparer deux
   organisations synthétiques et mesurer l'activation.
2. **Semaine 2 — usage** : faire exécuter le parcours à 3 utilisateurs,
   relever les blocages et comparer les décisions prises avec et sans cockpit.
3. **Semaine 3 — rétention** : rejouer une décision réelle anonymisée, mesurer
   le retour à 7 jours et les exports réutilisés.
4. **Semaine 4 — décision** : choisir BUSINESS multisite comme offre confirmée,
   corriger les deux irritants majeurs et décider si AGENCY entre en P1.

La sortie de la séquence est un choix de segment et de promesse, pas une
validation générale de toutes les fonctionnalités du dépôt.

## Entretiens de découverte

Les entretiens doivent partir du dernier problème rencontré, et non d'une
présentation des fonctionnalités. Pour chaque prospect BUSINESS, documenter :

1. Combien de sites et de biens sont suivis aujourd'hui ?
2. Où se trouve la source de vérité actuelle : tableur, logiciel, e-mails ou
   combinaison d'outils ?
3. Quelle décision multisite a été retardée ou prise avec des données
   incomplètes récemment ?
4. Combien de temps faut-il pour produire un état fiable pour un dirigeant ou
   un propriétaire ?
5. Quelle action opérationnelle est le plus souvent oubliée ou mal attribuée ?
6. Quel export ou quelle intégration est indispensable pour remplacer le
   retraitement manuel ?
7. Quel résultat mesurable justifierait un abonnement après le pilote ?

Une réponse n'est comptée comme preuve que si elle décrit un événement passé,
un coût ou une durée. Les intentions générales (« cela pourrait m'intéresser »)
ne valident pas le besoin.

## Hypothèse de tarification

Le prix ne doit pas être fixé par comparaison directe avec Rentila. Tester une
facturation liée à la complexité opérationnelle :

- un socle BUSINESS par organisation ;
- un palier selon le nombre de sites actifs ;
- un nombre limité d'utilisateurs inclus, puis un supplément transparent ;
- les connecteurs ou services avancés séparés uniquement après preuve d'usage.

Pendant le pilote, présenter trois niveaux sans paiement réel :

| Niveau | Test à observer |
| --- | --- |
| Essentiel | Le cockpit et les exports suffisent-ils pour démarrer ? |
| Équipe | La valeur de l'assignation, de l'audit et des workflows justifie-t-elle un palier ? |
| Connecté | Les intégrations évitent-elles assez de retraitement pour être facturées séparément ? |

Mesurer le niveau choisi, l'objection principale et le résultat que le
prospect voudrait contractualiser. Ne pas utiliser un prix artificiellement bas
pour compenser une friction produit ; sinon le test confond intérêt commercial
et remise.
