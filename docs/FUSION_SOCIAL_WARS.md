# Fusion de Social Wars dans Social Empires

But : agrandir le jeu avec le contenu de Social Wars (dépôt `AcidCaos/socialwarriors`) sans en faire un
deuxième jeu collé à côté. Il n'y a qu'un client (Social Empires), un serveur, une économie, une
progression ; le contenu de Social Wars y entre comme une nouvelle époque de l'histoire.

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
  (`p.cannon`, `p.laser`, `p.arrow`…) et sont renommés (`p.sw_cannon`…).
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

Les outils restent reproductibles : tout est généré depuis le dépôt Social Wars (chemin passé en argument),
rien n'est modifié à la main dans les fichiers produits.
