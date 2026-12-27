# Sillage 1.2

Lecteur de musique de bureau en Python. L’interface et les commandes sont en français.

## Le vinyle animé

Lance un titre dans **Lecteur**. Le disque derrière la pochette accélère jusqu’à 33⅓ tours par minute. Quand tu appuies sur pause, il ralentit puis s’immobilise. Il repart de cette position à la reprise. Tu peux parcourir le morceau sans déplacer le disque. La pochette reste fixe.

Si tu utilises déjà Sillage 1.1, ferme le lecteur et lance la nouvelle version depuis le dossier extrait. Elle reprend la bibliothèque, les favoris et les réglages du même compte utilisateur. Tu peux garder l’ancienne version. Pour réutiliser l’installation de Sillage 1.1 sans télécharger à nouveau ses composants, copie simplement les trois nouveaux fichiers `design.py`, `sillage.py` et `Lancer.py` dans le dossier de la version 1.1 en remplaçant les anciennes copies.

## Démarrage

1. Décompresse **tout** le dossier Sillage-1.2 dans un emplacement où tu peux écrire, par exemple dans tes Documents. Garde le dossier `assets` avec les fichiers Python.
2. Installe si besoin [Python](https://www.python.org/downloads/) en version 3.10 ou plus récente. Python 3.15 en 64 bits convient. Sous Windows, active l’ajout de Python au PATH si l’installateur le propose.
3. Lance le lecteur depuis le dossier extrait.

| Système | Démarrage |
| --- | --- |
| Windows | Double-clique sur `Lancer-Sillage.bat`. Tu peux aussi exécuter `py -3 Lancer.py` dans le dossier. |
| macOS | Dans Terminal, ouvre le dossier et exécute `python3 Lancer.py`. |
| Linux | Dans un terminal, exécute `python3 Lancer.py` depuis le dossier. Python doit disposer de `venv` et de `pip`. |

Le premier lancement nécessite Internet pour installer les dépendances dans le sous-dossier privé `.venv`. Attends l’ouverture de la fenêtre. La lecture de tes fichiers se fait ensuite hors ligne. Garde la console ouverte pendant l’écoute si le lecteur en a ouvert une.

## Écouter tes morceaux

- Clique sur **Choisir des fichiers** ou **Ouvrir un dossier**. Tu peux aussi glisser des fichiers ou un dossier dans la fenêtre. Les sous-dossiers sont inclus.
- Depuis **Lecteur**, l’import démarre la première piste sélectionnée. Depuis **Bibliothèque**, tu peux ajouter d’autres titres sans interrompre celui qui joue. Clique sur une ligne pour lancer le titre.
- Clique ou fais glisser le curseur sur la forme d’onde pour te déplacer dans le morceau. Son tracé se précise après l’analyse du fichier.
- Le cœur ajoute le titre aux **Favoris**. **Voir tout** affiche la suite de la file. Les flèches croisées mélangent l’ordre. Le bouton de répétition alterne entre la file en boucle, le morceau en boucle et le mode normal.
- L’icône des réglages près du volume ouvre l’égaliseur à cinq bandes. Choisis un préréglage ou déplace les curseurs. **Neutre** remet toutes les bandes à zéro.
- La roue dentée donne accès à l’import, à l’égaliseur et aux raccourcis.

### Fichiers et pochettes

Sillage lit les MP3, les FLAC, les WAV PCM et les OGG Vorbis. Il affiche les balises de titre et d’artiste quand elles sont présentes. Sinon, le nom du fichier sert de titre.

La pochette intégrée au morceau est prioritaire. À défaut, place une image à côté du fichier, par exemple `Plein soleil.jpg` pour `Plein soleil.mp3`, ou utilise un nom commun à l’album comme `cover.jpg`, `folder.png`, `front.jpg`, `pochette.jpg` ou `album.jpg`. Les fichiers JPG, JPEG, PNG et WebP sont acceptés. Si aucune image ne convient, le lecteur affiche l’illustration de la côte. Après modification d’une pochette ou d’une balise, réimporte le fichier.

La bibliothèque, les favoris, le volume, le dernier titre et l’égaliseur sont conservés dans le fichier local `bibliotheque.json` du répertoire d’application Sillage de ton système. Le lecteur rouvre le dernier titre en pause, au début. Il garde les chemins vers tes fichiers. Il ne les déplace pas et ne modifie pas leurs balises. La croix dans **Bibliothèque** retire uniquement le titre de la liste. Si tu as déplacé un album, retire ses anciennes entrées puis réimporte le dossier.

Aucune musique n’est fournie. Les titres visibles dans la capture ont servi aux essais.

## Écouter sur la TV

Sillage peut envoyer la musique vers une TV ou une enceinte compatible **DLNA** sur le réseau. Chromecast et AirPlay ne sont pas pris en charge.

1. Allume la TV et connecte-la au même réseau que le PC. Active au besoin le partage multimédia (DLNA) dans ses réglages.
2. Dans Sillage, clique sur la roue dentée, puis sur **Sortie audio…**. Attends quelques secondes.
3. Choisis la ligne **Réseau :** qui correspond à ta TV. Si le pare-feu Windows le demande, autorise l’accès sur les réseaux privés.

Sous Windows, `Sillage-TV.cmd` lance le lecteur et cherche la TV. S’il n’en trouve qu’une, il la choisit sans demander.

La même liste propose les sorties du PC (haut-parleurs, casque, HDMI, Bluetooth). Pour revenir au PC, choisis **Sortie par défaut du PC**.

Sur la TV :

- La lecture, la pause, l’avance, le volume et la coupure du son se commandent depuis Sillage, selon ce que la TV accepte.
- L’égaliseur ne s’applique pas : la TV reçoit le fichier d’origine.
- Le MP3 et le WAV sont les plus sûrs. La lecture des FLAC et des OGG dépend de la TV.
- Laisse Sillage ouvert et le PC allumé : c’est lui qui fournit le fichier à la TV.
- La sortie choisie n’est pas mémorisée à la fermeture.

## Ambiances

La roue dentée propose **Ambiance** : Aucune, Studio, Salle de spectacle, Concert, Cathédrale ou Plein air. Ces effets simulent un lieu et s’ajoutent à l’égaliseur. Ils s’appliquent aux sorties du PC, pas à la TV. Le choix est mémorisé.

## Créer un exécutable (Windows)

Double-clique sur `Creer-Exe.bat`, avec une connexion Internet. L’exécutable `Sillage.exe` est créé dans le dossier `dist`. Si [Inno Setup 6](https://jrsoftware.org/isdl.php) est installé, l’installateur `Sillage-Setup.exe` l’est aussi.

## Raccourcis

| Touche | Action |
| --- | --- |
| Espace | Lecture ou pause |
| ← / → | Reculer ou avancer de cinq secondes |
| Ctrl + ← / → | Titre précédent ou suivant |
| ↑ / ↓ | Baisser ou monter le volume |
| M | Couper ou rétablir le son |
| F | Ajouter ou retirer des favoris |
| Ctrl + O | Choisir des fichiers |
| Ctrl + Maj + O | Choisir un dossier |
| Ctrl + F | Rechercher par titre, artiste, album ou nom de fichier |
| Ctrl + E | Ouvrir l’égaliseur |
| Ctrl + 1, 2 ou 3 | Lecteur, bibliothèque ou favoris |
| Échap | Revenir au lecteur |

Sur Mac, utilise ⌘ à la place de Ctrl. Pour quitter le champ de recherche et revenir au lecteur, appuie sur Échap.

## Dépannage

Si la TV n’apparaît pas, vérifie qu’elle est allumée, sur le même réseau, et que le pare-feu autorise Sillage.

Si le lancement échoue, vérifie que l’archive a été extraite, que Python est disponible et que le premier lancement peut accéder à Internet. Sur Linux, utilise une session graphique avec une sortie audio configurée. Si les fichiers ont été déplacés sur une autre machine, extrais une copie neuve de l’archive pour recréer l’environnement.

Pour une installation manuelle, active ton propre environnement virtuel et exécute les commandes suivantes depuis le dossier du lecteur.

```sh
python -m pip install -r requirements.txt
python sillage.py
```

On peut également fournir des chemins de fichiers ou de dossiers en arguments à `sillage.py`.

L’application elle-même ne demande ni FFmpeg ni VLC.

## Composants

L’interface utilise PySide6 Essentials, le décodage et la sortie audio utilisent miniaudio, les métadonnées sont lues par Mutagen et le traitement du signal utilise NumPy. Les polices DM Sans sont incluses sous licence SIL Open Font License, reproduite dans `assets/OFL.txt`. L’illustration par défaut provient de la maquette de Sillage.
