# Vigie Djibouti, l'application (Flutter)

L'application mobile du site Vigie Djibouti. Elle ne refait aucun calcul : elle lit le site par son API JSON
(`interface_web/suivi/api.py`) et montre la même chose, adaptée au téléphone.

| Onglet | Ce qu'il montre | Adresse lue |
|---|---|---|
| Le port | La mer du jour (calme, agitée, tempête), le score, le journal de bord, les faits et leurs sources, le trafic, les prévisions, l'équipage, l'historique | `/api/accueil/` |
| Météo | Temps, vent, vagues, cinq jours, alertes, séismes, image satellite | `/api/capteurs/` |
| Navires | Les navires à quai, par famille, et ceux qu'on attend à Doraleh | `/api/navires/` |
| Analyses | Toutes les analyses, le détail de chacune, la salle de validation, le lancement d'une nouvelle et son suivi en direct | `/api/analyses/`, `/api/lancer/` |
| Épreuve | La crise de 2023 rejouée et les mesures des modèles | `/api/epreuve/` |

« Demander à la Vigie » (loupe en haut de l'accueil) utilise `/api/question/`. Les réglages (curseurs en haut de l'accueil)
changent l'adresse du site lu : le site en ligne par défaut, ou le PC du projet sur le même réseau.

## Comptes

L'application s'ouvre sur la page de connexion : sans compte, on n'entre pas (l'icône en haut à gauche règle l'adresse du site).
Les comptes sont ceux du site, créés par `gerer_comptes.bat` ; le lecteur lit tout, l'officier de permanence lance, arrête, trie les faits et signe un niveau vert ; le validateur
(commandant de port, agent de sûreté) signe aussi l'orange, et le rouge à deux. Les rôles sont ceux du site (README principal).
Le site donne un jeton de 30 jours (`/api/connexion/`), gardé sur le téléphone ; le mot de passe n'est pas gardé.
Se déconnecter, ou changer d'adresse de site, efface le jeton.

## Installer sur un téléphone Android

Scanner le QR code « Installer l'application » (page `/application/` du site, ou `livrables/QR_codes`), ou copier
`Vigie_Djibouti.apk` (dossier `livrables`) sur le téléphone ; l'ouvrir, et accepter l'installation d'une source inconnue.

## Mises à jour

Au lancement, l'application lit `/api/version/` ; si le site publie un numéro plus grand que le sien (`lib/version.dart`),
elle propose la nouvelle version, qui s'installe par-dessus. Publier une version : `publier_apk.bat` (dossier `agent_djibouti`).
L'icône est la bouée-hublot du site (`interface_web/suivi/static/suivi/img/favicon.svg`), en icône adaptative Android.

## Compiler

Flutter 3.41 ou plus récent. Attention : la compilation Android échoue si le chemin du dossier contient une virgule
(c'est le cas du dossier du projet, « AI Sectorielle, Secteur portuaire ») : copier `app_flutter` dans un dossier sans virgule pour compiler l'APK.

```
flutter pub get
flutter run                      # sur un téléphone branché ou un émulateur
flutter build apk --release      # build/app/outputs/flutter-apk/app-release.apk
flutter build web --release      # build/web : la version navigateur (ajouter ?onglet=1 à l'adresse pour ouvrir un onglet)
flutter build windows --release  # build/windows/x64/runner/Release
```

Le site en ligne s'endort après 15 minutes sans visite : le premier écran peut alors mettre une minute à s'afficher.
