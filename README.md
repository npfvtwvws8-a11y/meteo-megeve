# Météo Megève — V13 Web
Projet de Théophile Paget.

## Tester sur Mac
Python 3.10 ou plus récent. Aucun paquet à installer.
Dans Terminal, ouvrir ce dossier (écrire `cd ` puis glisser le dossier dans Terminal).
Exécuter :
```bash
python3 meteo.py
python3 -m http.server 8000 --directory public
```
Ouvrir http://localhost:8000. Arrêter le serveur local avec Ctrl+C.

## Publier gratuitement (usage personnel non commercial)
1. Créer un dépôt **public** nommé `meteo-megeve` sur https://github.com/new, initialisé avec un README.
2. Sur GitHub, dans **Add file > Upload files**, déposer `meteo.py`, le dossier `site` entier (index.html, style.css, site.js, logo.png) et ce README. Valider sur la branche main. Vérifier que les fichiers du dossier site sont bien dans site/, pas à la racine.
3. Dans **Settings > Pages > Build and deployment**, choisir **GitHub Actions** comme source.
4. Si le dossier caché .github n'a pas été transféré, cliquer **Add file > Create new file**, saisir exactement `.github/workflows/meteo.yml` comme nom et copier le contenu du fichier visible `meteo.yml` fourni. Valider sur main. Ne pas utiliser le fichier visible meteo.yml à la racine comme workflow.
5. Ouvrir **Actions > Météo Megève — calcul et publication** et cliquer **Run workflow** si aucun calcul n'est parti après le commit. Attendre la réussite, puis retrouver l'adresse dans Settings > Pages.
6. L'adresse est généralement `https://TON-IDENTIFIANT.github.io/meteo-megeve/`.

Le calcul est demandé à 00h17, 03h17, etc. en UTC, et lors d'une modification de main. Un échec du moteur interrompt la publication et conserve le site précédent. Le site signale les prévisions de plus de six heures. GitHub peut retarder des exécutions et désactiver les déclenchements planifiés après 60 jours sans activité sur un dépôt public ; réactiver le workflow depuis Actions si nécessaire. Il n'y a pas de garantie de disponibilité absolue.

## Méthode et limites
Les neuf modèles sont interrogés séparément sur Open-Meteo ; pondération expérimentale par échéance, plafonnée par famille, avec neuf jours suivants et jour en cours. Les champs absents restent absents. Aucune mesure locale ni correction statistique validée intégrée à cette version. Les altitudes sont imposées ; les coordonnées approximatives reprises de la version précédente doivent être confirmées. La neige mélange la neige native du modèle et une estimation physique (température humide, densité et fraction neigeuse). La limite pluie-neige n'est calculée que lorsque la probabilité issue de la source est strictement supérieure à 90 % ; les probabilités ne sont pas exportées. Cette prévision ne doit pas servir de référence de sécurité en montagne.

Open-Meteo : API gratuite pour une utilisation non commerciale, limites et disponibilité selon leurs conditions : https://open-meteo.com/en/terms. Attribution présente sur le site. Si usage commercial, vérifier la licence d'accès appropriée.
