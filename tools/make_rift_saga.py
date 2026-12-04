"""The Steel Rift: the second saga, made of the mission maps of Social Wars.

At the end of the Black Moon Eclipse the broken moon leaves a rift open on another era, the Steel
Era (docs/FUSION_SOCIAL_WARS.md). Through it come the factions of Social Wars: each chapter of
the saga is a mission map of Social Wars (villages/quest/<id>.json of the socialwarriors
repository), played as one of our adventure islands (QuestIslaHardGeneric: every enemy unit
must be killed, the buildings shoot or block, the decorations stay neutral).

Both games use the same grid (100 x 100 tiles) and the same sprites: a map keeps its layout.
For each chapter the tool:

- converts every item of the map to our id (30000 + its id in Social Wars, as
  tools/import_socialwars.py). An item the packs of the Steel Era already have is used as it
  is; the others are written to the pack of the saga, not sold (in_store 0): the units of the
  factions (with their weapon, read in the client of Social Wars), their walls, turrets and
  buildings (copies of our Dark Orc wall, tower and house: enemies of the map) and the
  scenery (trees, bridges: copies of our Tree, neutral);
- mirrors the map when its base is on the east side, and clears the landing place of the
  player (the east side of the hardcore islands, around the tile 90,50);
- on the ice of Frostforge, puts our snowy pines in place of the green groves of Social Wars;
- writes villages/quests/<quest id>.save.json.

Writes:
  config/content/saga_rift.json (new_items, isles, strings), config/content/goals_rift.json,
  villages/quests/1000001[11-15].save.json, the sprites of the new items and their effects.

Usage: python tools/make_rift_saga.py <socialwarriors folder>
"""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from import_socialwars import (BEAM_WEAPON, ERA, OWN_EFFECTS, copy_effect, copy_graphics, first_img,  # noqa: E402
	level, make_thumbnail, new_id, shooting, unit_entry, weapons)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUESTS = os.path.join(ROOT, "villages", "quests")
TEMPLATE = "100000043"  # a hardcore island: its save gives the fields of a quest map
PACK = "config/content/saga_rift.json"
GOALS = "config/content/goals_rift.json"

# our items whose fields the enemies of the maps take
WALL_BASE, TOWER_BASE, HOUSE_BASE, SCENERY_BASE, ISLAND_BASE = "1442", "1443", "1445", "1208", "1506"
# items of the maps that are left out: General Mike is the hero of the player in Social Wars
DROP = {"1017"}
# the landing place of the player on a hardcore island (getInitTile: 90,50) stays free
LANDING = (82, 42, 99, 58)

CHAPTERS = [
	{"quest": "100000111", "mission": "100000008", "island": 6321, "name": "Iron Fang Isle",
		"mirror": True, "terrain": "ID_LAND_SELVA", "min_level": 41, "x": 5199, "y": 258,
		"win": {"u": {"31004": 3}}, "win3": {"u": {"31133": 3}},
		"text": "The Steel Rift, chapter 1. The black moon broke and left a rift in the sky: through it falls "
			"another era, the Steel Era. The Iron Orks have built a fortress of steel on Iron Fang Isle, with "
			"turrets, zoldiers and bear riders. Tear it down! Reward: 3 Tank III (3 Ork Bear Knights on 3 stars).",
		"fr": "La Faille d'Acier, chapitre 1. La lune noire s'est brisée et a laissé une faille dans le ciel : "
			"par elle tombe une autre époque, l'Ère d'Acier. Les Orks de fer ont bâti une forteresse d'acier sur "
			"Iron Fang Isle, avec des tourelles, des zoldats et des chevaucheurs d'ours. Abattez-la ! "
			"Récompense : 3 Tank III (3 Ork Bear Knight avec 3 étoiles).",
		"goal": ("The rift in the sky", "The broken moon has opened a rift on the Steel Era and the Iron Orks "
			"pour out of it. Sail to Iron Fang Isle (World > Quests, last page) and tear down their fortress!",
			"Par la lune brisée s'est ouverte une faille sur l'Ère d'Acier, et les Orks de fer en sortent. "
			"Naviguez jusqu'à Iron Fang Isle (Monde > Quêtes, dernière page) et abattez leur forteresse !")},
	{"quest": "100000112", "mission": "100000017", "island": 6322, "name": "Frostforge",
		"mirror": False, "terrain": "ID_LAND_HIELO", "min_level": 44, "x": 5211, "y": 494,
		"swap": {"930": 6326, "905": None},  # on the ice: snowy pines instead of the green trees
		"requires": "100000111", "win": {"u": {"31028": 3}}, "win3": {"u": {"31161": 1}},
		"text": "The Steel Rift, chapter 2. The Space Vikings have landed on the ice of Frostforge: a war "
			"camp of airships, motosquads and rune golems. Break their camp before the next ship comes "
			"through the rift! Reward: 3 Helicopter II (a Rune Golem on 3 stars).",
		"fr": "La Faille d'Acier, chapitre 2. Les Vikings de l'espace se sont posés sur la glace de Frostforge : "
			"un camp de guerre de dirigeables, de motos et de golems runiques. Brisez leur camp avant que le "
			"prochain navire ne passe la faille ! Récompense : 3 Helicopter II (un Rune Golem avec 3 étoiles).",
		"goal": ("Vikings on the ice", "Space Vikings have landed on the ice of Frostforge. Break their war "
			"camp, the second chapter of the Steel Rift!",
			"Des Vikings de l'espace se sont posés sur la glace de Frostforge. Brisez leur camp de guerre, "
			"le deuxième chapitre de la Faille d'Acier !")},
	{"quest": "100000113", "mission": "100000018", "island": 6323, "name": "Xeno Dunes",
		"mirror": False, "terrain": "ID_LAND_DESIERTO", "min_level": 47, "x": 5423, "y": 398,
		"requires": "100000112", "win": {"u": {"31048": 2}}, "win3": {"u": {"31170": 1}},
		"text": "The Steel Rift, chapter 3. In the dunes the rift has dropped a hive of Aliens: claws, horns "
			"and Xplosive beasts behind a wall of living stone. Burn the hive! Reward: 2 Stealth Fighters "
			"(an Alien Instigator on 3 stars).",
		"fr": "La Faille d'Acier, chapitre 3. Dans les dunes, la faille a lâché une ruche d'Aliens : griffes, "
			"cornes et bêtes explosives derrière un mur de pierre vivante. Brûlez la ruche ! Récompense : "
			"2 Stealth Fighter (un Alien Instigator avec 3 étoiles).",
		"goal": ("The hive in the dunes", "A hive of Aliens grows in the Xeno Dunes. Burn it before it "
			"spreads to your islands!",
			"Une ruche d'Aliens grandit dans les Xeno Dunes. Brûlez-la avant qu'elle ne gagne vos îles !")},
	{"quest": "100000114", "mission": "100000019", "island": 6324, "name": "Steelweb Mire",
		"mirror": False, "terrain": "ID_LAND_MINERAL", "min_level": 50, "x": 5649, "y": 258,
		"requires": "100000113", "win": {"u": {"31242": 1}}, "win3": {"u": {"31217": 1}},
		"text": "The Steel Rift, chapter 4. The mechanical spiders weave webs of steel over the rocks of "
			"Steelweb Mire: poison, claws and huge spiders in the maze of their walls. Find the way through "
			"the web! Reward: a Hercules Mech (a Brutus Mech on 3 stars).",
		"fr": "La Faille d'Acier, chapitre 4. Les araignées mécaniques tissent des toiles d'acier sur les "
			"rochers de Steelweb Mire : poison, griffes et araignées géantes dans le labyrinthe de leurs murs. "
			"Trouvez le chemin à travers la toile ! Récompense : un Hercules Mech (un Brutus Mech avec 3 étoiles).",
		"goal": ("The web of steel", "Mechanical spiders weave their webs over Steelweb Mire. Find the way "
			"through their maze!",
			"Des araignées mécaniques tissent leurs toiles sur Steelweb Mire. Trouvez le chemin à travers leur "
			"labyrinthe !")},
	{"quest": "100000115", "mission": "100000026", "island": 6325, "name": "The Nebular Gate",
		"mirror": False, "terrain": "ID_LAND_SELVA", "min_level": 54, "x": 5641, "y": 500, "class": 5,
		"requires": "100000114", "win": {"g": 750000, "u": {"31282": 2}}, "win3": {"u": {"31228": 1}},
		"text": "The Steel Rift, last chapter. The rift opens on the Nebular Gate, held by the Nebular "
			"warriors: knights, priests, dragon riders and the Swamp Monster. Defeat their army and close "
			"the rift for good! Reward: 750 000 gold and 2 Dino Rider Elves (the Swamp Monster joins you on "
			"3 stars).",
		"fr": "La Faille d'Acier, dernier chapitre. La faille s'ouvre sur la Porte Nébulaire, gardée par les "
			"guerriers Nébulaires : chevaliers, prêtres, chevaucheurs de dragons et le Swamp Monster. Battez "
			"leur armée et refermez la faille pour de bon ! Récompense : 750 000 or et 2 Dino Rider Elf "
			"(le Swamp Monster vous rejoint avec 3 étoiles).",
		"goal": ("Close the rift", "The rift opens on the Nebular Gate. Defeat the Nebular warriors and close "
			"the rift for good!",
			"La faille s'ouvre sur la Porte Nébulaire. Battez les guerriers Nébulaires et refermez la faille "
			"pour de bon !")},
]
# our snowy pines (the picture of the item 914), neutral as the trees of the maps
SNOWY_PINES = {"id": 6326, "from": int(SCENERY_BASE), "set": {"name": "Snowy Pines", "img_name": "pinosnevados2x2",
	"width": 2, "height": 2, "in_store": 0, "min_level": 44, "new_item": 0}}  # level of Frostforge
REQUIRES_FIRST = "100000104"  # the total eclipse, last island of the first saga
TEXT_ID = 20111  # literal ids of the loading texts (SAGA_RIFT_<n>_DESCRIP)
GOAL_ID = 3301
GOAL_CHARACTERS = ["nino_07.png", "nino_04.png", "nino_08.png", "nino_03.png", "nino_07.png"]


def nbsp(text):
	"""French typography of config/lang/fr.json: a no-break space before ! ? : ;"""
	for mark in "!?:;":
		text = text.replace(" " + mark, "\u00a0" + mark)
	return text


def kind(item):
	"""unit, wall, turret, building or scenery: what an item of Social Wars is on a map."""
	if item["type"] == "u":
		return "unit"
	group = item["group_type"] or ""
	if group == "WALL":
		return "wall"
	if group in ("TURRET", "FORTRESS", "BUNKER"):
		return "turret"  # (a tree of Social Wars has an attack too: it is cut for its wood)
	if group in ("ACADEMY", "HOUSING", "CANNON") or item["subcategory_id"] in ("11", "14", "17", "21", "23", "24"):
		return "building"
	return "scenery"  # trees, bridges, harbours, the props of the chapters of Social Wars


def enemy_entry(item, k, weapon):
	sw = {"name": item["name"].strip(), "img_name": first_img(item), "in_store": 0,
		"width": int(item["width"]), "height": int(item["height"]), "life": max(1, int(item["life"] or 1)),
		"min_level": level(item["min_level"]), "giftable": 0, "achievement": 0, "achievement_desc": "", "new_item": 0}
	if k == "unit":
		entry = unit_entry(item, weapon)
		entry["set"]["new_item"] = 0
		return entry
	base = {"wall": WALL_BASE, "turret": TOWER_BASE, "building": HOUSE_BASE, "scenery": SCENERY_BASE}[k]
	entry = {"id": new_id(item["id"]), "from": int(base), "set": sw}
	if k == "turret":
		entry["set"].update({"attack": 0, "attack_range": 0, "attack_interval": 0})
		shooting(entry, item, weapon)
	return entry


def convert_map(mission, chapter, by_id):
	"""[[sw id, x, y]] of the map, mirrored, its landing place cleared."""
	items = []
	for value in mission["maps"][0]["items"].values():
		sw, x, y = str(value[0]), int(value[1]), int(value[2])
		if sw in DROP or sw not in by_id:
			continue
		w, h = int(by_id[sw]["width"] or 1), int(by_id[sw]["height"] or 1)
		if chapter["mirror"]:
			x = 100 - x - w
		if not (0 <= x and x + w <= 100 and 0 <= y and y + h <= 100):
			continue
		x0, y0, x1, y1 = LANDING
		if x + w > x0 and x <= x1 and y + h > y0 and y <= y1:
			continue
		items.append([sw, x, y])
	return items


def write_map(quest_id, name, items):
	template = json.load(open(os.path.join(QUESTS, f"{TEMPLATE}.save.json"), encoding="utf-8"))
	save = copy.deepcopy(template)
	save["playerInfo"]["pid"] = quest_id
	save["playerInfo"]["name"] = name
	tail = template["maps"][0]["items"][0][4:]
	save["maps"][0]["items"] = [[int(i), x, y, 0] + copy.deepcopy(tail) for i, x, y in items]
	with open(os.path.join(QUESTS, f"{quest_id}.save.json"), "w", encoding="utf-8") as f:
		json.dump(save, f, separators=(",", ":"))


def known_ids():
	"""Ids of our config and of the packs (but the pack of this saga)."""
	ids = {str(i["id"]) for i in json.load(open(os.path.join(ROOT, "config", "main.json"), encoding="utf-8"))["items"]}
	folder = os.path.join(ROOT, "config", "content")
	for fname in os.listdir(folder):
		if fname.endswith(".json") and fname != os.path.basename(PACK):
			pack = json.load(open(os.path.join(folder, fname), encoding="utf-8"))
			ids |= {str(e["id"]) for e in pack.get("new_items", [])}
	return ids


def main(argv):
	if not argv:
		print(__doc__)
		return 2
	sw_dir = argv[0]
	config = json.load(open(os.path.join(sw_dir, "config", "main.json"), encoding="utf-8"))
	by_id = {i["id"]: i for i in config["items"]}
	ours = known_ids()
	weapon = weapons(sw_dir)
	new_items, effects, done = [], {}, set()
	isles, strings, goals = [], [], []
	for n, chapter in enumerate(CHAPTERS):
		mission = json.load(open(os.path.join(sw_dir, "villages", "quest", f"{chapter['mission']}.json"), encoding="utf-8"))
		items = convert_map(mission, chapter, by_id)
		swap = chapter.get("swap", {})
		ours_here = [[new_id(sw), x, y] for sw, x, y in items if sw not in swap]
		ours_here += [[swap[sw], x, y] for sw, x, y in items if swap.get(sw)]
		items = [i for i in items if i[0] not in swap]
		for sw, _, _ in items:
			if str(new_id(sw)) in ours or sw in done:
				continue
			done.add(sw)
			item = by_id[sw]
			k = kind(item)
			w = weapon.get(sw)
			entry = enemy_entry(item, k, BEAM_WEAPON.get(w, w))
			name = entry.get("projectile")
			if name and name not in OWN_EFFECTS:
				if name not in effects:
					effects[name] = copy_effect(sw_dir, name)
				if effects[name]:
					entry["projectile"] = effects[name]
				else:
					del entry["projectile"]
			new_items.append(entry)
			copy_graphics(sw_dir, item)
		write_map(chapter["quest"], chapter["name"], ours_here)
		units = sum(1 for sw, _, _ in items if by_id[sw]["type"] == "u")
		print(f"villages/quests/{chapter['quest']}.save.json: {chapter['name']} (mission {chapter['mission']} of "
			f"Social Wars): {len(ours_here)} items, {units} units")

		text = TEXT_ID + n
		new_items.append({"id": chapter["island"], "from": int(ISLAND_BASE),
			"set": {"name": chapter["name"], "min_level": chapter["min_level"]}})
		isle = {"quest": chapter["quest"], "tiles": "coast", "island": chapter["island"], "x": chapter["x"],
			"y": chapter["y"], "class": chapter.get("class", 4), "terrain": chapter["terrain"], "text": text,
			"min_level": chapter["min_level"], "requires": chapter.get("requires", REQUIRES_FIRST),
			"rewards": {"win": chapter["win"], "win3": chapter["win3"]}}
		isles.append(isle)
		strings.append({"id": text, "name": f"SAGA_RIFT_{n + 1}_DESCRIP", "text": chapter["text"], "fr": chapter["fr"]})
		title, description, _ = chapter["goal"]
		goals.append({"types": "complete_quest", "reward": 1500 + 500 * n, "title": title,
			"description": description, "orders": 1, "instructions": "", "id": GOAL_ID + n, "min_level": 1,
			"image": "none", "characters": GOAL_CHARACTERS[n],
			"params": json.dumps({"id": chapter["quest"], "difficulty": 1, "ammount": 1}, separators=(",", ":"))})
	new_items.append(SNOWY_PINES)
	if not os.path.isfile(os.path.join(ROOT, "assets", "buildingthumbs", f"{SNOWY_PINES['set']['img_name']}.jpg")):
		make_thumbnail(SNOWY_PINES["set"]["img_name"], False)  # the game has none (encyclopedia)
	last = CHAPTERS[-1]
	goals.append({"types": "complete_quest", "reward": 6000, "title": "Master of the Steel Rift",
		"description": "Win the Nebular Gate on 3 stars, and the Swamp Monster itself will join your army!",
		"orders": 1, "instructions": "", "id": GOAL_ID + len(CHAPTERS), "min_level": 1, "image": "none",
		"characters": "nino_03.png",
		"params": json.dumps({"id": last["quest"], "difficulty": 3, "ammount": 3}, separators=(",", ":"))})

	pack = {
		"name": "The Steel Rift",
		"description": "The second saga: five mission maps of Social Wars (tools/make_rift_saga.py), after the "
			"Black Moon Eclipse. Needs tools/patch_client_isles.py, tools/patch_client_quest_pages.py and the "
			"patches of the Steel Era in the client.",
		"era": ERA,
		"new_items": new_items, "isles": isles,
		"strings": [{k: v for k, v in s.items() if k != "fr"} for s in strings],
	}
	with open(os.path.join(ROOT, PACK), "w", encoding="utf-8") as f:
		json.dump(pack, f, indent="\t", ensure_ascii=False)
		f.write("\n")
	with open(os.path.join(ROOT, GOALS), "w", encoding="utf-8") as f:
		json.dump({"name": "The Steel Rift", "description": "Goals of the saga of config/content/saga_rift.json, "
			"after the Black Moon Eclipse", "goals": goals}, f, indent="\t", ensure_ascii=False)
		f.write("\n")
	# the French texts (config/lang/fr.json): loading texts and goals
	lang = os.path.join(ROOT, "config", "lang", "fr.json")
	fr = json.load(open(lang, encoding="utf-8"))
	for s in strings:
		fr[s["name"]] = nbsp(s["fr"])
	for n, chapter in enumerate(CHAPTERS):
		fr[f"GOAL_{GOAL_ID + n}_TITLE"] = {"The rift in the sky": "La faille dans le ciel",
			"Vikings on the ice": "Des Vikings sur la glace", "The hive in the dunes": "La ruche des dunes",
			"The web of steel": "La toile d'acier", "Close the rift": "Refermer la faille"}[chapter["goal"][0]]
		fr[f"GOAL_{GOAL_ID + n}_DESC"] = nbsp(chapter["goal"][2])
	fr[f"GOAL_{GOAL_ID + len(CHAPTERS)}_TITLE"] = "Maître de la Faille d'Acier"
	fr[f"GOAL_{GOAL_ID + len(CHAPTERS)}_DESC"] = nbsp("Gagnez la Porte Nébulaire avec 3 étoiles, et le Swamp Monster "
		"lui-même rejoindra votre armée !")
	with open(lang, "w", encoding="utf-8") as f:
		json.dump(fr, f, indent="\t", ensure_ascii=False)
		f.write("\n")
	kinds = {}
	for e in new_items:
		kinds[e["from"]] = kinds.get(e["from"], 0) + 1
	print(f"{PACK}: {len(new_items)} new items {kinds}; effects {sorted(v for v in effects.values() if v)}")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
