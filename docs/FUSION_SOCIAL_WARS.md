# Fusion de Social Wars dans Social Empires

But : agrandir le jeu avec le contenu de Social Wars (dépôt `AcidCaos/socialwarriors`) sans en faire un
deuxième jeu collé à côté. Il n'y a qu'un client (Social Empires), un serveur, une économie, une
progression ; le contenu de Social Wars y entre comme une nouvelle époque de l'histoire.

Captures du résultat (saga, combats, encyclopédie) : [CAPTURES.md](CAPTURES.md).

## 1. Ce que l'analyse a montré

### Les deux jeux partagent le même moteur

| | Social Empires (notre jeu) | Social Wars |
|---|---|---|
| Client | `SocialEmpires1.4.07sec_fixed.swf` (obfusqué, patché par `tools/patch_client_*.py`) | `Basesec_1.4.x` / `Debug_1.5.4.swf` (plus récent) |
| Serveur | Flask, très complet (tournois, saga, îles, packs) | Flask, version alpha 0.02a, dérivée du même code (mêmes commandes : `buy`, `end_quest`, `soulmixer_speedup`, `darts_*`…) |
| Objets | 1 587 (579 unités) | 778 (308 unités, 470 bâtiments et décorations) |
| Format des objets | `cost` + `cost_type`, `groups`, `flying`, `store_groups` | `costs` (plusieurs ressources), `group_type`, `properties` |
| Ressources | or, bois, nourriture, pierre (`g w f s`) | or, bois, pétrole, acier (`g w o s`) |
| Sprites | `assets/buildingsprites/<img_name>.swf` | `assets/sprites/<img_name>.swf` |
| Missions | 7 pages de carte, îles, boss | 23 cartes (`villages/quest/`) : missions scénarisées (convois, frappes aériennes) et 10 « hardcore » |

- Les sprites sont faits avec le même outil : même structure (symbole principal = `img_name`, animations par
  direction nommées `arquero1atacando3_4detras`, `...frente`…). **Test en jeu : un char, un avion, deux mechs
  et un soldat de Social Wars s'affichent et s'animent dans un village Social Empires sans aucune conversion.**
- Les noms de sprites ne se chevauchent pas (seul `terreno.swf` existe dans les deux jeux).
- Les identifiants d'objets se chevauchent (443 ids communs) : chaque objet importé reçoit un nouvel id.
- Social Empires contient déjà des clins d'œil à Social Wars (« Medieval Ether Messiah », « Metal T-Rex ») :
  une époque mécanique a donc sa place dans l'univers.

### Ce qui ne passe pas tel quel

- **Les projectiles.** Le client Social Empires choisit l'arme de chaque unité dans une table codée en dur
  (`IsoUnit.getProjectileTypeById`, un `switch` sur l'id ; par défaut : une flèche). Un char importé tirerait
  donc des flèches. Social Wars décrit ses armes dans un registre de « délégués » (mitrailleuses, rayons,
  tirs multiples, missiles) que notre client ne connaît pas.
  → Patch client : l'arme d'une unité est lue d'abord dans la config (`globals.SE_PROJECTILES`), sinon dans
  la table d'origine. Les fichiers d'effets de Social Wars (`p.bullet`, `p.tankMissile`, `p.missileM`,
  `p.laserBlue`…) sont copiés dans `assets/fx/` ; 8 noms existent dans les deux jeux avec un contenu différent
  (`p.cannon`, `p.laser`, `p.arrow`…) et sont renommés quand ils sont importés (`p.cannon` → `p.swCannon`).
- **Les mécaniques propres à Social Wars** (laboratoire de recherche, fusion atomique, maison des enchères,
  pétrole et acier, missions scénarisées) sont dans le client Social Wars : on ne les reprend pas. Leur contenu
  (unités, défenses, décors, cartes) est repris avec les mécaniques de Social Empires.
- **Les missions scénarisées** (escorter un convoi, frappe aérienne) dépendent de classes du client
  Social Wars. Leurs cartes peuvent servir de combats « tout détruire » ; les 10 cartes hardcore passent telles quelles.
- **Le poids.** Les 322 sprites d'unités font 237 Mo, les bâtiments et décors 49 Mo. On importe une sélection :
  les unités qui ne doublonnent pas celles de Social Empires, et les objets des cartes de mission
  (252 objets, 96 Mo). Le client ne charge un sprite que lorsqu'il est affiché : pas de coût en jeu,
  seulement en taille d'installation.

## 2. Comment le contenu entre dans l'histoire : « La Faille d'Acier »

Fin de la saga de l'Éclipse : en avalant la lune noire, Nyxara a déchiré le ciel. Après sa chute, la lune brisée
laisse une **faille** ouverte sur une autre époque, l'Ère d'Acier. Par la faille arrivent :

- **les envahisseurs** (les factions ennemies de Social Wars : Orks de fer, Aliens, Araignées mécaniques,
  guerriers Nébulaires, Vikings de l'espace) : ce sont les ennemis de la nouvelle saga ;
- **la Légion d'Acier** (l'armée humaine de Social Wars : soldats, bazookas, chars, avions, mechs), réfugiée
  dans nos îles : elle devient l'alliée du joueur.

Une seule progression :

1. Au niveau 40, après l'Éclipse Totale, la saga 2 s'ouvre sur la carte des quêtes (îles de la Faille,
   cartes de mission de Social Wars converties : bases Orks, nids d'araignées, avant-postes aliens).
2. Chaque chapitre gagné ramène des unités de la Légion (récompenses), puis les débloque à l'achat.
3. Les unités de la Légion arrivent dans la boutique, onglet Armée, dans un groupe « Ère d'Acier » avec des
   niveaux requis échelonnés (soldats d'abord, chars et avions ensuite, mechs géants en dernier).
4. Les défenses et décors de l'Ère d'Acier (tourelles, murs, bunkers, décorations) rejoignent les onglets
   Défense et Décorations.

Une seule économie : les prix sont convertis vers les ressources de Social Empires (l'acier devient de la
pierre, le pétrole est compté en or ; les unités premium restent en cash), et les statistiques sont
recalées sur les unités Social Empires de même puissance pour garder l'équilibre.

## 3. Plan de travail

| Étape | Contenu | Vérification |
|---|---|---|
| 1 | Patch client « projectiles par config » + import des effets de Social Wars | combat : un char tire des obus, un soldat des balles |
| 2 | `tools/import_socialwars.py` : lit le dépôt Social Wars, copie sprites et vignettes, convertit les objets (nouvel id, prix, groupes, vol, arme) vers un pack `config/content/` | serveur : pack chargé, aucun sprite manquant |
| 3 | Unités de la Légion dans la boutique (Ère d'Acier), noms français, équilibrage | achat, entraînement, combat, captures |
| 4 | Défenses et décors de l'Ère d'Acier | pose dans le village, combat contre les tourelles |
| 5 | Saga 2 « La Faille d'Acier » : cartes de mission converties, textes, récompenses, objectifs, image de carte | chaque chapitre joué, captures |
| 6 | Encyclopédie : filtre Ère d'Acier ; documentation | captures |

### Avancement

- **Étapes 1 à 3 faites.** `tools/patch_client_projectiles.py` (appliqué au client), `tools/import_socialwars.py`
  et le pack `config/content/units_steel_legion.json` : 69 bâtiments d'entraînement et 69 unités, 11 effets de tir
  (`p.bullet`, `p.bulletBig`, `p.missileM`, `p.rocketM`, `p.laserBlue`, `p.swCannon`…), 51 Mo.
  Vérifié en jeu : l'Académie I s'achète (onglet Attaque, après les casernes) et se pose, entraîne des Soldats,
  s'améliore en Académie II qui entraîne des Soldats II ; au combat (Île mystérieuse) les soldats tirent des balles
  aux côtés des dragons, sans erreur dans la console.
- **Étape 4 faite.** Le pack `config/content/items_steel_era.json` : 46 défenses (21 tourelles, 13 murs, 4
  forteresses, 5 bunkers, et 3 défenses ennemies hors boutique pour les cartes de la saga 2) et 31 décors.
  `tools/patch_client_tower_projectiles.py` (appliqué au client) : une tour dont l'id n'est pas connu du client
  tire le projectile de `globals.SE_PROJECTILES` au lieu d'une flèche, et `Projectiles.preloadProjectiles`
  accepte un nom seul (avant, il ne chargeait rien pour un nom : erreur #1065 au premier tir).
  Vérifié en jeu : les tourelles, les murs et les décors sont dans la boutique avec leurs images ; la Dual-Rocket
  Turret et la Victory Arch s'achètent et se posent dans le village ; sur l'Île mystérieuse, des
  tourelles (Tesla, mitrailleuses, roquettes), la Forteresse I et un bunker tirent sur les dragons, sans erreur
  dans la console.
- Choix faits à l'import (défenses) :
  - catégories du jeu : tourelles → Tours, murs → Murs, forteresses → Châteaux, bunkers → Refuges (ils abritent
    des troupes comme les refuges et tirent) ;
  - Social Wars dessine les tirs des tourelles laser et Tesla en rayons (pas de vol) ; nos tours tirent des
    projectiles : laser bleu et l'éclair de la Tour de foudre du jeu ;
  - les Forteresses II et IV ne sont pas vendues : on les obtient en améliorant la Forteresse I, comme nos
    châteaux ; les forteresses d'entraînement de la Légion (82, 84, 85) tirent aussi.
- **Étape 5 faite.** La saga 2 « La Faille d'Acier » : `tools/make_rift_saga.py` convertit 5 cartes de mission
  de Social Wars en villages de quête (`villages/quests/100000111` à `100000115`) et écrit les packs
  `config/content/saga_rift.json` (îles, textes, récompenses) et `goals_rift.json` (6 objectifs), plus les textes
  français dans `config/lang/fr.json`. `tools/make_rift_page.py` peint la huitième page de la carte des quêtes
  (`quests_manager_img_8.jpg` : « Steel Rift Map », la faille, une maquette de chaque île, et en bas une
  fusée écrasée sur un banc de sable, un navire de guerre et un rocher), et
  `tools/patch_client_quest_pages.py` (appliqué au client) passe la carte des quêtes de 7 à 8 pages.

  | Chapitre | Île | Ennemis | Niveau | Récompense (3 étoiles) |
  |---|---|---|---|---|
  | 1 | Iron Fang Isle (jungle) | Orks de fer | 41 | 3 Tank III (3 Ork Bear Knight) |
  | 2 | Frostforge (glace) | Vikings de l'espace | 44 | 3 Helicopter II (Rune Golem) |
  | 3 | Xeno Dunes (désert) | Aliens | 47 | 2 Stealth Fighter (Alien Instigator) |
  | 4 | Steelweb Mire (minerai) | Araignées mécaniques, Brutus Mech | 50 | Hercules Mech (Brutus Mech) |
  | 5 | The Nebular Gate (jungle) | Guerriers Nébulaires | 54 | 750 000 or et 2 Dino Rider Elf (Swamp Monster) |

  Vérifié en jeu : la page 8 et ses cinq îles (verrous de niveau, étoiles), le texte de chaque chapitre en
  français, et le combat sur les cinq cartes (côte, bâtiments et unités ennemis, tirs) sans erreur dans la
  console. Chapitre 1 gagné en jeu (1 étoile) : fenêtre « Résultat de la mission », et les 3 Tank III de la
  récompense arrivent au dépôt du village ; le chapitre suivant reste ouvert.
  Deux défauts vus pendant ce test sont corrigés dans le client : après une quête de la saga, la carte se
  rouvre sur la page 8 et non sur la page 1 (`tools/patch_client_quest_return.py`) ; les chiffres du combat ne
  restent plus figés par-dessus la fenêtre de résultat (`tools/patch_client_quest_end.py`). Vérifié sur une
  deuxième victoire du chapitre 1 (2 étoiles).
- Choix faits pour la saga 2 :
  - le chapitre 1 s'ouvre après l'Éclipse Totale ; chaque chapitre demande le précédent ;
  - murs, tourelles et bâtiments de Social Wars restent ceux du jeu d'origine (sprites importés) ; leur rôle au
    combat est celui des murs, tours et maisons orks de Social Empires ; arbres et rochers sont neutres ;
  - la zone d'arrivée des troupes (coin 82-99, 42-58) est vidée sur chaque carte ; la carte du chapitre 1 est
    retournée pour que la base ork soit face au débarquement ;
  - Frostforge : les arbres de Social Wars sont remplacés par des pins enneigés sur la glace.
- **Étape 6 faite.** L'encyclopédie (`/encyclopedia`, Ctrl+E) a un menu « Ère » : Social Empires, ou l'Ère
  d'Acier en tout (293 fiches) ou par origine : Légion d'Acier (138), Défenses et décors (77), Envahisseurs de la
  Faille (40), Bases de la Faille (38). Les fiches de l'Ère d'Acier ont un badge et leur origine à la place de
  la race. Fonctionnement :
  - les packs `units_steel_legion.json`, `items_steel_era.json` et `saga_rift.json` ont le champ `era: "steel"`
    (écrit par les outils d'import) ; `get_game_config.py` retient le pack de chaque objet ajouté
    (`get_content_origin`) et `encyclopedia.py` en tire l'ère et l'origine ;
  - toutes les fiches ont une vignette : celles que Social Wars n'a pas (Rune Golem, Bridge) sont dessinées
    depuis le sprite par `tools/import_socialwars.py` ; les pins enneigés par `tools/make_rift_saga.py` ; les
    cinq îles reprennent leur modèle réduit de la page 8 (`tools/make_rift_page.py`) ;
  - les bâtiments ennemis et les îles ont le niveau de leur chapitre (avant : celui de l'objet copié, 8 ou 40).
  Vérifié : les filtres, les fiches et `/encyclopedia?era=steel`, sans erreur dans la console.
- Choix faits à l'import :
  - un bâtiment garde son prix (l'acier devient de la pierre, le pétrole de l'or), une unité coûte la somme de ses
    ressources en or et rapporte un dixième de son prix en XP, comme les unités du jeu ;
  - niveau = 40 + 0,6 × niveau Social Wars (Académie I : 41 … Char V : 72) ;
  - les noms restent ceux du jeu d'origine (les objets du jeu ne sont pas traduits) ;
  - onglets : soldats → Infanterie, bazookas et mortiers → Archers, véhicules terrestres → Cavalerie, avions,
    robots et mechs → Spéciaux ;
  - non importés : ouvriers, soigneurs, animaux, bateaux et camions, frappe aérienne, Ms. Evilia.

Les outils restent reproductibles : tout est généré depuis le dépôt Social Wars (chemin passé en argument),
rien n'est modifié à la main dans les fichiers produits.
