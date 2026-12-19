# Énergie Maison pour Home Assistant

Intégration Home Assistant qui suit en temps réel **la production solaire, la batterie, la recharge de la voiture électrique et la facture d'électricité**. Elle est pensée pour Enphase (Envoy) et fonctionne avec n'importe quels capteurs de puissance.

Elle remplace le « package » YAML et ses rechercher/remplacer : on choisit ses capteurs dans l'interface, et les prix du contrat se règlent directement sur l'appareil.

## Ce que ça apporte

| | Package YAML (`yaml/`) | Intégration (`custom_components/`) |
|---|---|---|
| Installation | copier-coller, remplacer le n° de série, redémarrer | HACS + assistant de configuration |
| Choix des capteurs | rechercher/remplacer dans le fichier | menus déroulants (Envoy détecté automatiquement) |
| Changement de prix | **tout le mois est recalculé** au nouveau prix | chaque kWh garde le prix de son heure de consommation |
| Bascule HP/HC | automatisation toutes les 15 min | à chaque mesure |
| Tarifs après redémarrage | dépend de la version du fichier | toujours conservés |
| Tests | aucun | tests automatiques à chaque modification |

## Installation

### Avec HACS (recommandé)

1. HACS > ⋮ > **Dépôts personnalisés**, ajouter `https://github.com/yottacloud-hub/ha-energymanager`, catégorie **Intégration**.
2. Rechercher **Énergie Maison**, puis **Télécharger**. Redémarrer Home Assistant.
3. Paramètres > Appareils et services > **Ajouter une intégration** > *Énergie Maison*.

### À la main

Copier le dossier `custom_components/energie_maison` dans `/config/custom_components/` (par exemple avec Studio Code Server), redémarrer, puis ajouter l'intégration comme ci-dessus.

> Si tu utilisais le package `energie_maison.yaml`, retire-le de `/config/packages/` avant d'installer l'intégration : les deux créent des entités aux mêmes noms.

## Configuration

L'assistant demande :

| Champ | Exemple Enphase | Obligatoire |
|---|---|---|
| Production solaire | `sensor.envoy_…_current_power_production` | oui |
| Réseau (net) : + achat / − revente | `sensor.envoy_…_current_net_power_consumption` | oui |
| Batterie (puissance) : + décharge / − charge | `sensor.envoy_…_current_battery_discharge` | non |
| Batterie (niveau %) | `sensor.envoy_…_battery` | non |
| Borne VE (puissance) | ta borne | non |

Si l'Envoy est présent, ces champs sont pré-remplis. Les unités W et kW sont gérées automatiquement. Si ton capteur réseau ou batterie a le signe inverse, coche « Inverser le signe ». Tu peux tout modifier ensuite avec **Configurer** sur l'intégration.

Ensuite, sur l'appareil **Énergie Maison**, renseigne :

- l'abonnement mensuel TTC ;
- le prix Base, ou HP et HC avec l'interrupteur *Contrat Heures Pleines / Heures Creuses* et les horaires ;
- le prix de revente du surplus.

## Tableau de bord

Le fichier [`dashboards/energie.yaml`](dashboards/energie.yaml) contient le tableau de bord en 3 onglets : **Maintenant**, **Coûts** et **Réglages**. Il n'utilise que des cartes natives, donc pas besoin de HACS pour l'affichage.

Pour l'installer : Paramètres > Tableaux de bord > ton tableau > crayon > ⋮ > **Éditeur de configuration brute**, puis remplacer tout le contenu. Il n'y a aucun numéro de série à modifier.

Dans les jauges de l'onglet *Maintenant*, ajuste `max: 9000` à la puissance crête de ton installation.

## Entités créées

Toutes commencent par `energie_`, comme dans l'ancien package : les cartes existantes continuent de fonctionner.

- **Instantané** (W) : `puissance_solaire`, `puissance_reseau_nette`, `puissance_import`, `puissance_export`, `puissance_maison`, `puissance_batterie`, `batterie_en_charge`, `batterie_en_decharge`, `puissance_ve`, `consommation_maison_hors_ve`, `batterie_niveau`, `tarif_en_cours`, `prix_actuel`, `cout_instantane`, `autonomie_instantanee`
- **Compteurs cumulés** (kWh, compatibles avec le tableau de bord *Énergie* natif de HA) : `compteur_solaire`, `compteur_import`, `compteur_import_hp`, `compteur_import_hc`, `compteur_export`, `compteur_maison`, `compteur_ve`, `compteur_batterie_charge`, `compteur_batterie_decharge`
- **Par période**, `_jour`, `_mois` et `_annee` : `solaire`, `maison`, `import` (+ `_hp`/`_hc`), `export`, `ve`, `cout_reseau`, `revente`, `abonnement`, `facture_nette`, `economies_solaire`, `cout_ve`, `autonomie`, `autoconsommation`
- **Projections** : `projection_facture_mois`, `projection_facture_annee`
- **Réglages** : `number.energie_prix_hp`, `number.energie_prix_hc`, `number.energie_prix_revente`, `number.energie_abonnement_mensuel`, `switch.energie_hphc_actif`, `time.energie_hc_debut`, `time.energie_hc_fin`
- **Remise à zéro** : `button.energie_remise_a_zero_compteurs` remet tous les compteurs (kWh et €) à zéro, par exemple après avoir corrigé un capteur source. Les prix du contrat sont conservés, et l'historique des graphiques de Home Assistant aussi.

## Comment c'est calculé

- **Conso maison** = solaire + réseau net + décharge batterie (VE inclus). Le capteur de consommation de l'Envoy compte parfois la charge de la batterie avec la maison, d'où ce choix.
- Les puissances sont intégrées en kWh toutes les 30 s et à chaque nouvelle mesure. Si Home Assistant a été arrêté plus de 10 minutes, la période d'arrêt n'est pas comptée.
- **Coût réseau** : chaque kWh acheté est compté au prix HP, HC ou Base du moment.
- **Économies** : énergie consommée sans passer par le réseau × prix du moment, plus la revente.
- **Facture nette** = achats réseau + abonnement − revente. L'abonnement est compté au prorata pour le jour et depuis le 1er janvier pour l'année.
- **Coût VE** : part des achats réseau au prorata de la consommation de la voiture.
- **Projections** : coût variable du mois (ou de l'année) extrapolé, plus l'abonnement.
- Les compteurs partent de zéro à l'installation. Les chiffres du mois deviennent parlants après quelques jours.

## Version YAML (sans intégration)

Le dossier [`yaml/`](yaml/) contient le package d'origine (`energie_maison.yaml`) et son tableau de bord. Ils restent utilisables si tu ne veux pas installer d'intégration personnalisée.

## Développement

```bash
pip install -r requirements_test.txt
```

```bash
pytest
```

Les tests du moteur de calcul (`tests/test_engine.py`) ne dépendent pas de Home Assistant. Ceux de `tests/test_init.py` lancent un Home Assistant de test.
