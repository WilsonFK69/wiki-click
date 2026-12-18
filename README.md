# Wiki Click — la course Wikipédia

Va d'une page Wikipédia à une autre en cliquant uniquement sur les liens bleus des articles.
Le moins de clics possible gagne. Le jeu calcule aussi le chemin le plus court, et on peut
jouer à plusieurs en temps réel dans des salons.

## Jouer sur son ordinateur

```bash
python3 server.py
```

Puis ouvrir l'adresse affichée (`http://localhost:8080`). Les joueurs connectés au même Wi-Fi
utilisent la seconde adresse affichée. Aucune installation n'est nécessaire : seulement Python 3.

### Raccourci sur le bureau (Mac)

```bash
bash outils/creer-raccourci-mac.sh
```

Crée « Wiki Click.app » sur le Bureau : un double-clic lance le serveur (s'il ne tourne pas déjà)
et ouvre le jeu dans le navigateur. À relancer si le dossier du jeu change de place.
L'icône est dessinée par `outils/icone.swift`.

## Mettre le jeu en ligne (gratuit, avec Render)

1. **Mettre le code sur GitHub**
   - Créer un compte sur <https://github.com> si besoin.
   - Créer un nouveau dépôt (bouton « New repository »), par exemple `wiki-click`.
   - Envoyer le code (depuis ce dossier) :
     ```bash
     git remote add origin https://github.com/TON-PSEUDO/wiki-click.git
     git push -u origin main
     ```
2. **Créer le site sur Render**
   - Créer un compte sur <https://render.com> (on peut se connecter avec GitHub).
   - Cliquer sur **New → Blueprint**, choisir le dépôt `wiki-click`.
   - Render lit le fichier `render.yaml` et configure tout seul le service. Valider.
3. Après une ou deux minutes, le jeu est disponible à une adresse du type
   `https://wiki-click.onrender.com`. Il suffit de partager ce lien.

Chaque nouveau `git push` met automatiquement le site à jour.

### À savoir avec l'offre gratuite de Render

- Le site **s'endort après 15 minutes sans visite**. La première visite suivante prend environ
  une minute à charger, ensuite tout est normal.
- Les salons sont gardés en mémoire : un redémarrage ou une mise à jour du site
  ferme les salons en cours (il suffit d'en recréer un).

### Autres hébergeurs

Le fichier `Procfile` permet aussi d'utiliser Railway, Fly.io, Heroku… : la commande de
démarrage est `python3 server.py`, et le serveur utilise le port fourni par l'hébergeur
(variable d'environnement `PORT`).

## Fichiers

- `index.html` : tout le jeu (interface, règles, calcul du chemin le plus court).
- `server.py` : le serveur (sert la page et gère les salons multijoueur).
- `render.yaml`, `Procfile` : configuration pour les hébergeurs.
