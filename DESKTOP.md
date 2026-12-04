# Social Empires – version desktop

Une application Windows / Linux qui lance le jeu sans navigateur et sans plugin Flash :

- le serveur de jeu (Python / Flask) tourne en local, sur `127.0.0.1` seulement ;
- le jeu Flash est lu par [Ruffle](https://ruffle.rs) (WebAssembly), inclus dans l'application ;
- tout fonctionne hors ligne : l'application bloque toute requête qui ne va pas vers le serveur local.

## Installer

Les builds sont produits par GitHub Actions (workflow *Desktop build*) :

| Système | Fichier |
| --- | --- |
| Windows | `Social-Empires-<version>-win-x64.exe` (installateur) ou `…-win-x64.zip` (portable, sur les releases) |
| Linux | `Social-Empires-<version>-linux-x86_64.AppImage` (`chmod +x` puis lancer) |

Une release est publiée automatiquement quand un tag `v*` est poussé (`git tag v0.5.0 && git push --tags`).
Pour chaque push sur `desktop-electron`, les fichiers sont dans les *artifacts* du run (gardés 7 jours).

## Menus

| Menu | Contenu |
| --- | --- |
| **Jeu** | écran de connexion (Ctrl+H), encyclopédie (Ctrl+E), recharger (F5), plein écran (F11), zoom |
| **Affichage** | adapter le jeu à la fenêtre, qualité graphique (Haute / Moyenne / Basse), langue (Français / English) |
| **Partie** | vitesse de production et d'entraînement (x1, x2, x4), ressources récoltées (x1, x2, x3) |
| **Fichiers** | restaurer une sauvegarde automatique, exporter / importer une sauvegarde, dossiers des sauvegardes, mods et journaux, configuration du serveur |
| **Aide** | page du projet, outils de développement, à propos |

Les réglages de la fenêtre sont dans `desktop-settings.json`. Changer la vitesse ou les récoltes redémarre le serveur
(quelques secondes) puis recharge la partie.

## Contenu ajouté

- **Calendrier d'événements** : l'Île de la Forge infernale, le Dragon de Pâques, le Défi d'ivoire et la Forge de nuit
  tournent automatiquement, une semaine chacun. Chaque nouvelle édition d'un événement repart de zéro pour le joueur.
  Réglage : `event_calendar` dans `server_config.json` (`enabled`, `days_per_event`, `rotation`).
  Avec `"enabled": false`, la liste `events` (dates fixes) est utilisée comme avant.
  - Dans la fenêtre de l'Île de la Forge infernale, chaque objet avait l'image, le compteur et le bouton d'un autre
    (le crâne s'appelait « Cuivre », « Forger » était sous le minerai de fer) : Ruffle ne parcourt pas la liste des
    objets dans le même ordre que Flash. Le bouton d'achat du croc recouvrait la carte du crâne et disparaissait à la
    fin du temps de recharge. Corrigé dans le client par `tools/patch_client_forge.py`.
  - La fenêtre du Dragon de Pâques dépassait en haut de la zone de jeu (titre et bouton de fermeture coupés) :
    une fenêtre qui ne tient pas est maintenant déplacée et, si besoin, réduite (`tools/patch_client_popups.py`).
- **Chroniques de l'Empire** : 17 nouveaux objectifs de fin de partie après « Golden Hall »
  (nids de dragons et de monstres, temple du dragon suprême, îles en 2 et 3 étoiles, JcJ…), avec des récompenses en or.
  Les rangs des niveaux et d'honneur sont traduits (`RANK_<NOM>`, `HONOR_RANK_<id>`).
  Les objectifs se trouvent dans `config/content/goals_*.json` ; un nouveau fichier ajoute une nouvelle série.
- **Légendes de l'Empire** (`config/content/units_legends.json`) :
  - 35 nouvelles collections d'unités (Cadeaux > Unités) pour les familles de dragons sans collection
    (Saint-Georges, Runique, Ivoire, Cerbère, Forge du tonnerre, Abysses…), les dieux, les colosses et les tourbillons :
    114 unités de plus à collectionner (504 → 618), chaque collection terminée donne sa récompense ;
  - les packs d'unités inachevés du jeu d'origine (« NOT SET UP / DO NOT BUY ») sont terminés et en vente :
    Pack des Légendes (boss de quêtes jouables, 30 000 or), Gladiateurs, Dragons furieux, Dieux et Colosses ;
    les packs de dragons épiques et anciens ont un contenu cohérent avec leur nom ;
  - quatre dragons cachés deviennent des unités du joueur (ils étaient marqués ennemis et attaquaient la carte).
  Un fichier `units_*.json` peut ajouter des chaînes, des collections, des packs et modifier des unités ;
  ce qui est incohérent (unité inconnue, déjà dans une collection, sans image) est ignoré et signalé dans le journal.
- **La Frontière** : l'île passe de 9 à 25 parcelles. Les 16 parcelles autour du carré 3 × 3 (l'anneau
  extérieur de la grille 5 × 5) s'achètent comme les autres, avec le panneau « À vendre », une fois une parcelle
  voisine possédée (au-dessus, en dessous, ou à gauche ou à droite sur la même rangée) : chaque joueur dessine la forme de son île. Prix progressifs, de 600 000 à 4 000 000 d'or
  (ou 65 à 140 cash), et 5 objectifs « Frontière » (12, 15, 19, 22 et 25 parcelles).
  - Le client du jeu est modifié par `tools/patch_client_lands.py` (déjà appliqué aux fichiers de `assets/flash/`,
    `--check` pour vérifier) ; les prix sont dans `config/content/lands_frontier.json`.
    On construit sur la Frontière comme ailleurs : le jeu d'origine vendait à chaque chargement tout ce qui se
    trouvait sur l'anneau extérieur, ce nettoyage est retiré. Arbres, mines et animaux apparaissent sur les
    parcelles libres, jamais sur celles du joueur ; les trolls restent sur les parcelles libres de l'anneau
    extérieur (loin du village de départ, comme dans le jeu d'origine), puis sur les autres une fois l'anneau
    acheté. Les attaques arrivent toujours par les bords de la carte.
  - En solo, l'exigence de voisins réels pour acheter une extension est retirée (elle bloquait la partie à la
    2e extension) : `lands.neighbors_required` dans `server_config.json`.
  - Le serveur vérifie chaque achat (parcelle de la grille, libre, voisine d'une parcelle possédée, prix existant).
- **Seigneurs rivaux** (`config/content/rivals.json`) : 12 empires gérés par le jeu, du niveau 8 au niveau 75, à
  attaquer dans *Monde > JcJ*. Sans eux, la recherche d'adversaire d'une partie solo échouait toujours après avoir
  coûté 500 or. Chaque rival est créé une fois dans le dossier `enemy/` des données ; après une attaque il est
  protégé par un bouclier pendant quelques heures (`pvp.shield_hours_after_attack_pve`) et ses ressources reviennent
  avec le temps. Les victoires donnent de l'honneur, qui fait monter le rang d'honneur.
  - Une attaque perdue rapporte de l'honneur selon les dégâts faits (0 à 10 points, une victoire en vaut 15) ;
    dans le jeu d'origine, abandonner tout de suite en rapportait le plus (50 points). Le client est corrigé par
    `tools/patch_client_pvp.py` et la valeur est dans `config/patch/3-pvp_honor.json`.
  - La vengeance depuis le journal d'attaques fonctionne (`pvp/pool/check`).
  - En combat, la mort d'une unité touchée par une tour de défense s'arrêtait à moitié (erreur du client à chaque
    tour détruite ou attaquante), et le minuteur des dragons lanceurs d'œufs continuait après leur mort en levant
    une erreur à chaque tick : corrigé par `tools/patch_client_battle.py` (1.4.07 et 0.9.26b).
  - La recherche d'adversaire choisit parmi les rivaux sans bouclier, au plus près du niveau du joueur ; elle tirait
    au hasard jusqu'à 2 200 fois et pouvait échouer (500 or perdus) alors que des rivaux étaient disponibles.
  - **Trophées d'événement** : les clés du Dragon de Pâques, du Défi d'ivoire et de la Forge de nuit, et les cornes
    de la Forge infernale, ne venaient que d'amis invités (ou de cash) : hors de portée d'une partie solo. Chaque
    seigneur rival battu pendant un événement remplit maintenant une clé (une corne sur l'île), une fois par rival et
    par édition. De retour au village, la fenêtre de l'événement montre la nouvelle clé sans recharger le jeu
    (`tools/patch_client_home.py` : le client ne relisait ces données qu'au démarrage).
- **Tournois des seigneurs** (*Monde > Tournoi*) : le mode tournoi du jeu était fermé (« En maintenance ») car il
  dépendait des serveurs d'origine et d'autres joueurs. On choisit une équipe de 20 unités au plus et une formation,
  puis on entre dans un tournoi (frais d'entrée en or ou en cash) contre trois seigneurs rivaux proches de son
  niveau, avec leur portrait. Chaque seigneur aligne une armée de la même force que la sienne, unité par unité
  (un peu plus faible, égale ou plus forte selon le seigneur ; un dragon remplace un dragon, un dieu un dieu ;
  les unités de la boutique d'abord, jamais d'engins de siège). On joue un match contre chacun dans l'arène, sans
  perdre d'unités ; pendant ce temps les seigneurs jouent leurs matchs entre eux (simulés par le serveur, avec le
  barème du jeu : 50 points pour une victoire, jusqu'à 25 pour l'armée restante et 25 pour l'armée ennemie
  détruite). Le meilleur score gagne le prix du tournoi (or ou cash et une unité, qui arrive dans l'inventaire) ;
  le prix de chaque tournoi change chaque jour. Quitter avant le premier match rembourse l'entrée.
  - Serveur : `tournament.py` (état dans `privateState._tournament`) et les services `tournaments/*.php` de
    `server.py` ; activation, images et grilles des quatre formations (classique, tortue, assaut, agressive, et leur
    miroir pour le défenseur) dans `config/patch/4-tournament.json`.
  - **Tournoi de la semaine** (bouton *Weekly Tournament*, compte à rebours jusqu'au lundi 00:00 UTC) : même partie
    contre trois des douze seigneurs, mais le prix dépend du classement de la semaine (onglet *Résultats*) : le
    meilleur tournoi du joueur face aux meilleurs scores des seigneurs, qui jouent un tournoi presque chaque jour
    (scores tirés de la semaine et du seigneur : le classement est le même d'une visite à l'autre). En fin de
    semaine, les dix premiers gagnent l'or et le dragon de leur place, versés à la visite suivante dans les
    ressources et l'entrepôt (`settle_weekly`, état dans `privateState._weekly`). Le client numérotait le top 10
    à partir de 0 : corrigé par `tools/patch_client_tournament.py`.
  - En arène, le minuteur de bombardement d'un dragon continuait après sa mort : corrigé par
    `tools/patch_client_battle.py`.
  - Les avatars du jeu (`config/avatars.json`) ne s'affichaient pas en mode desktop : leur adresse contient le port
    du serveur qui les a enregistrés (il change à chaque lancement) et rien n'est téléchargé hors ligne. Ils sont
    maintenant servis depuis `templates/`, et les seigneurs rivaux ont chacun un portrait (`pic` dans `rivals.json`).
- **L'Éclipse de la Lune Noire** (`config/content/saga_eclipse.json`) : une saga de quatre îles d'aventure, avec huit
  nouvelles créatures. Une lune noire a avalé le soleil ; Nyxara, la Reine sans Lune, change les créatures des îles.
  Les trois premières îles occupent les emplacements « ? » de la carte des quêtes que le jeu d'origine n'a jamais
  ouverts (*Monde > Quêtes*, pages 6 et 7), la quatrième remplace le rocher gris de la page 7 ; chaque chapitre s'ouvre une fois le précédent gagné, et son texte raconte
  l'histoire au chargement :
  1. **Cendrelune** (niveau 25) : l'avant-poste de Nyxara, des golems aux yeux violets et des loups sans lune.
     Victoire : 2 Golems de l'Éclipse ; 3 étoiles : un Loup sans Lune.
  2. **Givre Noir** (niveau 30) : une forteresse gelée, sur un sol de glace qu'aucune île du jeu n'avait, où le
     gardien des glaces est devenu le Colosse de l'Éclipse. Victoire : le Loup-garou de la Lune d'Argent ;
     3 étoiles : le Colosse de l'Éclipse.
  3. **Trône Noir** (niveau 35) : le trône de Nyxara au-dessus des nuages, gardé par le Dragon de l'Éclipse.
     Victoire : le Dragon de l'Éclipse ; 3 étoiles : Nyxara elle-même.
  4. **Éclipse Totale** (niveau 40) : le combat final. Nyxara revient en géante, la Reine de l'Éclipse (42 000 points
     de vie, portée 9), entourée de sa dernière armée. Victoire : 500 000 or et 2 Dragons de l'Éclipse ;
     3 étoiles : la Reine de l'Éclipse.

  Les créatures arrivent dans l'entrepôt (une seule fois par récompense). Cinq objectifs suivent la saga, après
  les Chroniques de l'Empire (`config/content/goals_eclipse.json`). Fonctionnement :
  - le client lit les îles dans la config (`globals.SE_ISLES` : boutons de la carte, verrou du chapitre précédent,
    classe de quête, texte de chargement, sol) : `tools/patch_client_isles.py` ; le serveur les construit à partir
    des `isles` d'un fichier `config/content/saga_*.json` (une île sans carte dans `villages/quests/` est ignorée) ;
  - les cartes de combat sont écrites par `tools/make_saga_maps.py` (graine fixe) ;
  - les créatures ont leurs propres sprites, faits à partir d'unités existantes avec de nouvelles couleurs
    (`tools/make_creature.py` : recoloration des images et des formes, nouveaux noms de classes pour que le
    jeu les charge à côté de l'original, `--scale` pour une créature géante) ;
  - les îles de la carte des quêtes sont peintes par `tools/make_isle_art.py` : la silhouette « ? » est effacée,
    une île d'une autre page est détourée et recolorée, et les créatures y sont posées, rendues par Ruffle
    (`tools/render_creature.py`, rendu sur fond noir et sur fond blanc pour retrouver la transparence).
- **La Légion d'Acier** (contenu de Social Wars, voir `docs/FUSION_SOCIAL_WARS.md`) : après la saga de l'Éclipse,
  l'armée de l'Ère d'Acier arrive dans la boutique (onglet Attaque, après les casernes) : 69 bâtiments
  d'entraînement (académies, garages, hangars, usines à robots) et l'unité que chacun entraîne (soldats, bazookas,
  chars, jeeps, hélicoptères, avions, croisés, elfes de l'espace, mechs), du niveau 41 au niveau 72. Chaque
  bâtiment s'améliore comme une caserne (Académie I → V). Fonctionnement :
  - `tools/import_socialwars.py <dossier socialwarriors>` lit le dépôt Social Wars et écrit le pack
    `config/content/units_steel_legion.json` (nouvel id = 30000 + id Social Wars, prix en ressources du jeu,
    niveaux après 40, groupes, vol), copie les sprites, les vignettes et les effets de tir ;
  - l'arme de chaque unité est lue dans le client de Social Wars (son registre d'unités) ; le client du jeu la lit
    dans la config (`globals.SE_PROJECTILES`, rempli par le champ `projectile` d'un pack) :
    `tools/patch_client_projectiles.py` (sinon toutes les unités importées tireraient des flèches) ;
  - les défenses de l'Ère d'Acier (onglet Défense) : 21 tourelles (mitrailleuses, lance-roquettes, laser, Tesla,
    canons), 13 murs (sacs de sable, béton, barbelés…), la Forteresse I qui s'améliore en II et IV, 5 bunkers
    qui abritent des troupes et tirent ; et 31 décors (arbres, fleurs, drapeaux, statues, fontaines, Victory
    Arch, Skyscraper). Pack `config/content/items_steel_era.json`, écrit par le même outil. Une tourelle
    tire l'arme de Social Wars : le client lit le projectile des tours dans la même table
    (`tools/patch_client_tower_projectiles.py`, qui charge aussi l'effet avant le premier tir) ;
  - `tools/avm2.py` désassemble le code d'un client Flash (utilisé par l'import, utile pour les patchs).
- **La Faille d'Acier** (saga 2, après l'Éclipse Totale) : la lune brisée ouvre une faille sur l'Ère d'Acier et
  les factions de Social Wars envahissent cinq îles, sur une nouvelle page de la carte des quêtes (« Steel Rift
  Map ») : Iron Fang Isle (Orks de fer, jungle, niveau 41), Frostforge (Vikings de l'espace, glace, 44), Xeno
  Dunes (Aliens, désert, 47), Steelweb Mire (araignées mécaniques, minerai, 50) et The Nebular Gate (guerriers
  Nébulaires, 54). Chaque île est une carte de mission de Social Wars, avec ses murailles, ses tourelles et ses
  troupes ; il faut tuer toutes les unités ennemies. Récompenses : des unités de la Légion d'Acier, et une
  unité ennemie (Rune Golem, Brutus Mech, Swamp Monster…) avec 3 étoiles ; 6 objectifs. Fonctionnement :
  - `tools/make_rift_saga.py <dossier socialwarriors>` convertit les cartes (même grille de 100 × 100 : la carte
    est gardée telle quelle, retournée si sa base est à l'est, le lieu de débarquement dégagé), importe les
    unités et bâtiments des factions (hors boutique) et écrit `config/content/saga_rift.json`,
    `config/content/goals_rift.json`, les cartes `villages/quests/100000111` à `115` et les textes français ;
  - la carte des quêtes a une 8ᵉ page : `tools/patch_client_quest_pages.py` (le client en chargeait 7) ; le
    serveur déclare l'image de la page de chaque île ajoutée ;
  - la carte s'ouvrait toujours sur la page de la prochaine quête de la campagne (page 1 pour un nouveau
    joueur), même au retour d'une quête de saga : `tools/patch_client_quest_return.py` la rouvre sur la page de
    la dernière île jouée quand celle-ci est plus loin (retenue dans le SharedObject des réglages du jeu) ;
  - les chiffres du combat (dégâts « -183 », or gagné « 1500 ») restaient figés par-dessus la fenêtre de
    résultat (un défaut du jeu d'origine) : `tools/patch_client_quest_end.py` vide le système de particules à
    l'ouverture de cette fenêtre ;
  - `tools/make_rift_page.py <dossier de travail> --render --sw <dossier socialwarriors> --font <police>` peint
    cette page : la faille dans le ciel, et chaque île en modèle réduit de sa carte (son sol, et les sprites
    Social Wars qui y vivent). En bas, entre les îles : un banc de sable (repris de la page 3) où s'est écrasée
    une fusée tombée de la faille, un navire de guerre de l'Ère d'Acier (sprites Social Wars absents du jeu)
    et un rocher herbu dans le coin, comme sur la page 2.
    Le même modèle réduit sert de vignette à l'île dans l'encyclopédie.
- **Des îles avec une vraie côte** : les sols des îles (désert, jungle, glace, minerai) ont une plage, une eau
  turquoise peu profonde, de l'écume et une côte découpée au lieu d'un losange de couleur plate coupé net ;
  l'intérieur a des nuances (dunes, herbe sèche, neige et glace, roche) sans joint entre les tuiles. La terre de
  l'empire est une prairie (zones d'herbe grasse et ensoleillée, brins, trèfle, touffes de fleurs) au lieu d'un
  vert uni ; les terres pas encore achetées gardent la même image, plus sombre. Fonctionnement :
  - `tools/make_shores.py <desert|ice|jungle|mineral> <original.swf> <out.swf>` redessine les images d'un sol
    (`assets/buildingsprites/terreno*.swf`) : la bande de côte (une image miroir pour les 4 côtés), les pointes
    des coins et l'intérieur, à partir d'un bruit périodique (graine fixe) ; `home` redessine la prairie de
    l'empire (`terreno.swf`) ;
  - `tools/preview_island.py <sol> coast <out.png>` montre une île sans lancer de combat ;
  - les îles des sagas et les îles « hardcore » étaient un seul sol plat sans rivage : le client lit maintenant les
    25 grandes tuiles d'une île dans la config (`globals.SE_ISLES.tiles`, `"tiles": "coast"` dans une île de
    `config/content/saga_*.json`) : `tools/patch_client_shores.py`.
- **Encyclopédie** des unités et bâtiments (recherche, filtres par race, type et ère, fiches détaillées).
  Le menu « Ère » isole le contenu de l'Ère d'Acier (Social Wars), en tout ou par origine : Légion d'Acier,
  Défenses et décors, Envahisseurs de la Faille, Bases de la Faille ; ces fiches portent un badge « ⚙ Ère
  d'Acier » et leur origine. L'ère vient du champ `era` d'un pack de `config/content/` ;
  `/encyclopedia?era=steel` ouvre directement sur l'Ère d'Acier.
- **Traduction française** du jeu (`config/lang/fr.json`), y compris les nouveaux objectifs (`GOAL_<id>_TITLE` / `GOAL_<id>_DESC`).
  Des textes des fenêtres des quêtes étaient écrits dans le client et restaient en anglais :
  `tools/patch_client_quest_texts.py` les remplace par des chaînes de la config : « Votre armée est prête au
  combat ! » (`POPUP_QUEST_ARMY_READY`), « chargement... » (`POPUP_QUEST_LOADING`), et l'onglet « Vos pertes »
  de la fenêtre de résultat (le client le remettait en anglais en changeant d'onglet).
- **Rythme de partie** : `gameplay.speed` et `gameplay.harvest` dans `server_config.json` (ou le menu *Partie*).

## Où sont les données

Un seul dossier, séparé de l'application (les mises à jour ne touchent pas aux parties) :

| Système | Dossier |
| --- | --- |
| Windows | `%APPDATA%\Social Empires` |
| Linux | `~/.config/Social Empires` |

| Contenu | Chemin |
| --- | --- |
| Sauvegardes | `saves/<id>.save.json` |
| Sauvegardes automatiques | `saves/backups/<id>/` (toutes les 15 minutes de jeu, les 10 dernières) |
| Configuration du serveur | `server_config.json` (les nouveaux réglages sont ajoutés automatiquement) |
| Mods | `mods/` et `mods/mods.txt` |
| Journal du serveur | `logs/server.log` |

Les sauvegardes sont écrites de façon atomique (fichier temporaire puis remplacement). Une sauvegarde abîmée est
restaurée automatiquement depuis la dernière sauvegarde automatique au démarrage.

## Développer

Prérequis : Python 3.10+ et Node.js 20+.

```bash
pip install -r requirements.txt
```

```bash
cd desktop && npm install
```

```bash
npm start
```

`npm start` lance Electron avec `../server.py` et le Python du système (`SE_PYTHON` pour en choisir un autre).

Le serveur seul, dans un navigateur, avec les réglages du mode desktop :

```bash
SE_DESKTOP=1 SE_DATA_DIR=/tmp/se-data python3 server.py
```

### Variables d'environnement du serveur

| Variable | Rôle |
| --- | --- |
| `SE_DATA_DIR` | dossier des données (sauvegardes, config, mods, journaux) |
| `SE_DESKTOP` | mode desktop : Ruffle uniquement, interface adaptée |
| `SE_OFFLINE` | aucune requête vers Internet (activé par défaut en mode desktop) |
| `SE_HOST`, `SE_PORT` | adresse d'écoute (l'application choisit un port libre à partir de 5050) |
| `SE_SECRET_KEY` | clé des sessions (gardée dans `secret.key` par l'application) |
| `SE_GAME_SPEED`, `SE_HARVEST` | multiplicateurs de vitesse et de récoltes |

## Construire

```bash
pip install pyinstaller
```

```bash
cd desktop && npm run dist:win
```

ou `npm run dist:linux`. `build_server.py` construit d'abord le serveur avec PyInstaller (`desktop/build/server`),
puis electron-builder produit les paquets dans `desktop/dist/`. Le jeu pèse environ 1,4 Go à cause des ressources graphiques.

## Performances

- Les fichiers statiques sont envoyés avec des en-têtes de cache : au deuxième lancement, le moteur Ruffle (14 Mo)
  et les ressources du jeu sont lus depuis le cache disque. Le cache est vidé après une mise à jour de l'application.
- La configuration du jeu (2,3 Mo de JSON) est sérialisée et signée une fois par langue, au lieu de chaque chargement.
- Qualité graphique réglable, journal Ruffle réduit aux erreurs, accélération GPU activée dans Electron.
