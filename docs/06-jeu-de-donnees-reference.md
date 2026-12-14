# Jeu de données métier de référence

## Objectif

Ce jeu est utilisé pour valider les calculs financiers et locatifs de manière
déterministe avant chaque mise en production. Les montants sont en EUR et les
dates sont fixes afin d'éviter les tests dépendants de la date courante.

## Données minimales

| Élément | Valeur |
|---|---:|
| Bien A | 100 m², occupé, site A |
| Dépense énergie A | 1 200 EUR, 2026-01-15 |
| Dépense maintenance A | 600 EUR, 2026-02-15 |
| Bien B | 50 m², vacant, site A |
| Loyer du bien A | 1 000 EUR/mois |
| Emprunt du bien A | 100 000 EUR restant, 800 EUR/mois |
| Taux USD/EUR au 2026-01-01 | 0,90 |

## Résultats attendus

- Dépenses annuelles EUR : **1 800 EUR**.
- Moyenne mensuelle : **150 EUR**.
- Coût moyen au m² : **12 EUR/m²**.
- Taux d'occupation : **50 %**.
- Service mensuel de la dette : **800 EUR**.
- Capital restant dû : **100 000 EUR**.
- Une dépense de 100 USD au 2026-01-15 convertit à **90 EUR**.
- Une devise sans taux applicable augmente `excluded_currency_count` et ne
  contribue pas au total.

## Règles d'acceptation

Les résultats doivent être vérifiés par les tests API avec une tolérance de
0,01 EUR. Toute modification d'une formule doit mettre à jour ce document,
les fixtures et le test correspondant. Les valeurs métier finales doivent être
validées par le propriétaire produit avant d'être utilisées comme référence
contractuelle.
