# Vigie Djibouti — prévoir les crises du port avec un agent IA

Prototype du projet « Analyse de crise avec un agent IA », thème « la prévision ». L'agent collecte l'actualité du port de Djibouti
et de sa zone en quatre langues (français, anglais, arabe, somali), réunit les articles qui racontent le même fait,
vérifie chaque fait sur 5 médias indépendants, calcule un score de risque et produit un rapport (Markdown, HTML, JSON).
Une personne accepte ou écarte chaque fait, puis signe. Tout tourne en local, gratuitement.

## Installation (Windows)

```powershell
cd agent_djibouti
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Modèle

| Fournisseur | Modèle | Coût | À prévoir |
| --- | --- | --- | --- |
| Local (par défaut) | `qwen3:4b-instruct`, via Ollama | gratuit, aucune clé | `ollama pull qwen3:4b-instruct` et `ollama pull embeddinggemma:300m-qat-q8_0` |
| Gemini | `gemini-3.5-flash-lite` | offre gratuite, quota journalier limité | `GEMINI_API_KEY`, créée sur Google AI Studio |
| Claude | `claude-opus-5-5` | payant | `ANTHROPIC_API_KEY`, crédits sur platform.claude.com |

Le fournisseur par défaut se règle dans `config.py` (`FOURNISSEUR`), ou à chaque exécution avec
`--fournisseur local|gemini|claude`, ou dans la fenêtre de lancement de l'interface.

En local, deux modes (`--mode`) :

- **rapide** (par défaut sur un PC sans GPU) : un petit modèle d'empreintes regroupe les titres qui parlent du
  même fait, les règles de `referentiel.py` donnent la catégorie, l'effet et la gravité, et le modèle de langue
  n'est appelé qu'à la fin, pour traduire les titres et écrire la synthèse ; 4 à 5 minutes ;
- **approfondi** : le modèle de langue lit et qualifie tous les articles ; plus de 30 minutes sans GPU.

En mode approfondi, l'agent envoie les articles au modèle par lots de 20, puis fusionne les événements
identiques. Si Ollama plante, il réessaie jusqu'à 3 fois ; un lot définitivement perdu est signalé dans
l'interface et dans le rapport, et le score est alors marqué incomplet.

### Passer sur un serveur GPU loué

Dans `config.py`, changer deux lignes : `PROFIL_LOCAL = "gpu"` (modèle `qwen3.8:27b`) et
`OLLAMA_URL = "http://127.0.0.1:11435"`, après avoir ouvert un tunnel SSH :

```powershell
ssh -L 11435:localhost:11434 utilisateur@serveur
```

Ne pas exposer le port d'Ollama sur Internet : il n'a pas de mot de passe.

## Exécution

```powershell
.venv\Scripts\python main.py                    # exécution complète, modèle local
.venv\Scripts\python main.py --modele gemma3:4b  # un autre modèle installé dans Ollama
.venv\Scripts\python main.py --fournisseur gemini # demande GEMINI_API_KEY
.venv\Scripts\python main.py --collecte-seule   # sans LLM : collecte et comptage des médias
.venv\Scripts\python main.py --sans-gdelt       # plus rapide (GDELT limite à 1 requête / 5 s)
.venv\Scripts\python main.py --jours 3 --min-sources 5
```

Chaque exécution crée `rapports/AAAA-MM-JJ_HHMM/` avec :

| Fichier | Contenu |
| --- | --- |
| `rapport.html` | tableau de bord : niveau, scores, événements, sources cliquables |
| `rapport.md` | même contenu en Markdown |
| `etat.json` | événements, statuts, scores, synthèse |
| `articles.json` | articles bruts collectés (reproductibilité) |
| `empreintes.npz` | empreintes des faits, pour la boîte à questions du site |
| `validation.json` | décisions et signature, une fois l'analyse validée |

`rapports/historique.csv` garde une ligne par exécution pour suivre l'évolution des scores.

## Interface web (Django) : Vigie Djibouti

Double-cliquer sur `lancer_interface.bat` : il ouvre Ollama si besoin, puis le navigateur. Sinon :

```powershell
cd interface_web
..\.venv\Scripts\python manage.py runserver
```

Puis ouvrir http://127.0.0.1:8000/.

- **Accueil** : la mer donne le niveau de risque (calme : vert, agitée : orange, tempête : rouge, brume :
  pas d'analyse complète). Météo, nouveautés depuis la dernière analyse, boîte à questions, faits en conteneurs.
- **Prévisions** (sur l'accueil) : les trois prochaines semaines à Djibouti, Bab el-Mandeb, Suez et au Cap, en éventail,
  avec la marge d'erreur et, en alerte, la prévision corrigée par l'actualité.
- **Carte** : quatre vues, la crise, les navires au port, leurs positions en direct et la région vue du ciel (NASA).
  `navires.py` relève les navires sur Maritime Optima et SGTD, et garde le relevé 15 minutes. Chaque navire est dessiné
  devant le quai de son type de cargaison : c'est une supposition, pas sa position exacte.
- **Salle de validation** : accepter ou écarter chaque fait (le score se recalcule), cocher six points, signer.
- **Fiche A4** et **bulletin radio** en quatre langues.
- **À l'épreuve** : la crise de 2023 rejouée, et les notes de nos modèles.
- **Page d'une analyse** : les cinq agents travaillent en direct sur le quai. Le bouton « Rejouer » rejoue
  une analyse passée à partir de son journal, sans appeler le modèle.
- **Mode présentation** : un événement par écran, au clavier (flèches), pour l'oral.

| Agent | Étape |
| --- | --- |
| Le Guetteur | collecte |
| Le Grutier | regroupement en événements |
| Le Douanier | vérification par 5 médias |
| Le Météorologue | score de risque |
| Le Capitaine | synthèse |

Tout est servi en local (polices comprises) ; « Couper les animations » se trouve en bas de page.

### Comptes et rôles

Le site sert quatre métiers du port (capitainerie, sûreté, exploitation, direction commerciale). Il est réservé aux comptes : la page de connexion vient avant le tableau de bord, et chacun ne voit ensuite que les boutons de son rôle :

| Rôle | Pour qui | Droits |
|---|---|---|
| Lecteur | exploitation, direction commerciale | tout lire ; ne change rien |
| Officier de permanence | capitainerie | lancer et arrêter une analyse, accepter ou écarter les faits, signer un niveau vert |
| Validateur | commandant de port, agent de sûreté | en plus : signer un niveau orange, rouvrir une analyse validée |
| Administrateur | équipe du projet | tous les droits |

Un niveau rouge demande **deux validateurs différents** : le premier pose un visa, le second contresigne. Le niveau qui décide est le plus haut entre celui de l'agent et celui recalculé après le tri : écarter des faits ne permet pas de signer seul un niveau rouge.
La signature porte le nom du compte connecté (plus de champ « Nom » à remplir).

Créer les comptes : double-cliquer sur `gerer_comptes.bat` (ou `python comptes.py`). Le mot de passe est demandé sans s'afficher ; `comptes.txt` ne garde que son empreinte (PBKDF2) et n'est jamais envoyé sur GitHub.
Changer un mot de passe déconnecte les anciennes sessions. Sur ce PC, **sans aucun compte**, le site reste ouvert comme avant (poste unique, pour la soutenance).
Sans connexion, on ne voit que la page de connexion (le compte `jury`, en lecture, est prévu pour la professeure). `VIGIE_PUBLIC=1` rouvrirait la lecture aux visiteurs.

### Version en ligne (Render)

Le site est aussi hébergé sur Render, offre gratuite : https://vigie-djibouti.onrender.com (réglages dans `render.yaml`).
Render n'a pas assez de mémoire pour Ollama : en ligne, l'agent analyse avec Gemini, ou avec les modèles locaux de ce PC par un tunnel.
Les variables se règlent dans Render (service vigie-djibouti, Environment) ; chaque changement redémarre le site.

| Variable | Rôle |
|---|---|
| `VIGIE_COMPTES` | les comptes : la ligne affichée par `python comptes.py render` (empreintes, pas de mot de passe) ; sans elle, personne ne peut entrer |
| `VIGIE_PUBLIC` | facultatif : `1` rouvre la lecture aux visiteurs sans compte |
| `GEMINI_API_KEY` | clé gratuite de Google AI Studio (aistudio.google.com) |
| `OLLAMA_URL` | facultatif : l'adresse affichée par `lancer_tunnel.bat` |

Modèles locaux en ligne : installer une fois cloudflared (`winget install --id Cloudflare.cloudflared`), ouvrir Ollama, double-cliquer sur `lancer_tunnel.bat` et coller l'adresse affichée dans `OLLAMA_URL`.
Le relais n'accepte que les requêtes portant le jeton tiré à chaque lancement, et refuse le téléchargement ou la suppression de modèles. L'adresse change à chaque lancement ; le PC doit rester allumé.

Le disque de Render n'est pas permanent : une analyse faite en ligne disparaît quand le site s'endort (15 minutes sans visite) ou redémarre. Un envoi sur la branche `main` du dépôt redéploie le site.

En ligne, Open-Meteo refuse souvent la météo (erreur 429 : l'adresse du serveur est partagée avec beaucoup d'autres sites) : le temps vient alors de MET Norway, et la page le signale.

### Application mobile (Flutter)

`app_flutter/` : l'application Android (et web, Windows) du site. Elle lit l'API JSON du site, `/api/…` (`suivi/api.py`), ouverte en lecture comme les pages ;
elle se connecte avec les mêmes comptes (`/api/connexion/` donne un jeton de 30 jours) pour lancer, trier, signer ou arrêter. Détails et compilation : `app_flutter/README.md`.

Installer : la page `/application/` du site (ouverte à tous) montre le QR code de l'APK et celui du site ; les mêmes, à imprimer, sont dans `livrables/QR_codes`.
L'APK est servi à `/app/vigie_djibouti.apk`.

**Mettre à jour l'application** : double-cliquer sur `publier_apk.bat`. Il monte le numéro de version, compile l'APK, le dépose dans
`interface_web/telechargement/` (avec `version.json`) et l'envoie sur le site. Au lancement suivant, chaque téléphone voit
« Nouvelle version » et l'installe par-dessus, sans perdre sa connexion. Toutes les versions sont signées par la même clé :
`app_flutter/android/vigie-djibouti.jks` et `key.properties`, jamais envoyés sur GitHub ni dans le zip. **Gardez-en une copie** :
sans eux, une nouvelle version ne pourra plus s'installer par-dessus (il faudrait désinstaller l'application).

## Pipeline

1. `collecte.py` : Google News (français, anglais, arabe, somali), GDELT, flux RSS maritimes ; dédoublonnage.
   `portwatch.py` : trafic réel des navires, mesuré par satellite et publié par [PortWatch](https://portwatch.imf.org) (FMI).
   `capteurs.py` : météo, houle et poussière (Open-Meteo), séismes (USGS), photo du jour (NASA).
2. `rapide.py` : le **Classeur** (`classeur.py`) rattrape les titres utiles oubliés par les règles, le **Regroupeur**
   (`regroupeur.py`) réunit les titres d'un même fait. Ces deux modèles sont entraînés dans `livrables/3_Modeles`.
   `analyse.py` : le mode approfondi.
3. `verification.py` : compte les médias indépendants (`medias.py` écarte blogs, agrégateurs et copies) ; sous 5 sources,
   recherche ciblée. `memoire.py` : les faits vérifiés restent comptés 30 jours, ceux qu'une personne écarte ne reviennent pas.
4. `score.py` (formule 2) : une menace de plus ne fait jamais baisser le score ; exiger plus de médias change l'étiquette
   « confirmé », pas le niveau ; un fait a l'âge de son dernier article. Une chute de trafic aggrave le score, un trafic
   normal ne l'allège pas. L'agent dit aussi si le niveau est solide.
5. `rapport.py` : synthèse rédigée par le modèle, rapport et historique.

`prevision.py` prévoit le trafic à 1, 2 et 3 semaines : moyenne des 4 dernières semaines, intervalle à 80 %, et en alerte
(orange ou rouge) une correction par l'erreur des 4 dernières prévisions faites en alerte, oubliée après six mois.

`rejeu.py` rejoue une période passée, semaine par semaine : `--periode 2023` (la crise), `temoin_2022` (avant la crise)
ou `crise_2026` (crise installée). `tests.py` : 20 tests automatiques.

Tous les paramètres (requêtes, flux, catégories, poids, seuils, modèle) sont dans `config.py`.

## Rester à jour : exécution quotidienne

```powershell
schtasks /Create /SC DAILY /ST 07:00 /TN "EtatPortDjibouti" `
  /TR "\"$PWD\.venv\Scripts\python.exe\" \"$PWD\main.py\" --sans-gdelt"
```

Ollama doit être ouvert à cette heure-là.

## Limites connues

- Google News ne donne qu'un titre et un court extrait : le modèle juge sur ces éléments, pas sur le texte entier.
- Deux sites d'un même groupe de presse sous des domaines différents comptent pour deux sources,
  sauf s'ils sont déclarés dans `ALIAS_MEDIAS`.
- Plusieurs médias qui citent la même source comptent pour plusieurs.
- Le Regroupeur rate plus d'une paire sur deux dans une crise qu'il n'a pas apprise.
- Le somali est mal traduit par le modèle local.
- GDELT est parfois lent ou refuse les requêtes trop rapprochées ; après deux refus, l'agent continue sans lui.
- PortWatch a quelques jours de retard et ne voit pas un navire qui éteint son signal AIS.
- Le score est une aide à la lecture, calibrée à la main : une personne doit valider avant toute diffusion.
