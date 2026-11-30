# Eau BRIVAL (non officiel) — Home Assistant

> 🚧 **Expérimental — ne pas utiliser pour l'instant.** Depuis fin novembre 2026, l'API de l'espace client refuse les requêtes de l'intégration (HTTP 403), alors que le site fonctionne dans un navigateur. Tant que la cause n'est pas comprise, l'intégration n'est pas proposée dans la liste officielle et peut ne pas fonctionner.

Intégration Home Assistant **non officielle** qui récupère votre **consommation d'eau jour par jour** depuis votre espace client **BRIVAL – L'eau de l'Ouest Briard** (brivalsmaepob.monespace.eau.veolia.fr), pour les abonnés équipés d'un compteur télérelevé.

> ⚠️ Projet indépendant, **sans lien avec BRIVAL, le SMAEP de l'Ouest Briard ni Veolia**. Il utilise, avec **vos propres identifiants**, les mêmes données que celles affichées dans votre espace client, et peut cesser de fonctionner si le site change. Utilisez-le pour votre propre abonnement uniquement.

## Ce que ça apporte

- **Statistique `brival_eau:consommation_eau`** (litres), compatible avec le tableau de bord **Énergie → Eau** : historique complet depuis le début de l'abonnement, jour par jour.
- Capteurs : **consommation du dernier jour relevé**, **index du compteur**, **moyenne sur 7 jours**.

## Sobriété

- **Un seul relevé par jour** (en fin de matinée, après la publication des données de la veille), même si Home Assistant redémarre.
- **Rattrapage automatique** : après une panne, les jours manquants sont récupérés au relevé suivant (mois en cours et mois précédent).
- **Cache local** : si l'espace client est indisponible, les données connues restent affichées.

## Installation (HACS)

1. HACS → Intégrations → ⋮ → **Dépôts personnalisés** → ajoutez `https://github.com/SteevenR/ha-brival-eau`, catégorie *Intégration*.
2. Installez **Eau BRIVAL (non officiel)** et redémarrez Home Assistant.
3. Paramètres → Appareils et services → **Ajouter une intégration** → *Eau BRIVAL* : e-mail, mot de passe et numéro d'abonnement.
4. Tableau de bord Énergie → **Consommation d'eau** → ajoutez la statistique *Consommation d'eau (BRIVAL)*.

## Limites

- Données en J-1 (le relevé du jour est publié le lendemain).
- Uniquement l'espace client BRIVAL ; les autres espaces Veolia (eau.veolia.fr, Eau d'Île-de-France…) ont leurs propres intégrations communautaires.

## Licence

MIT — voir [LICENSE](LICENSE).
