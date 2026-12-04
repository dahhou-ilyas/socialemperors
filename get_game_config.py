import json
import os
import jsonpatch
import random
import time
import datetime
import logging

from mods import *
from bundle import MODS_DIR, CONFIG_DIR, CONFIG_PATCH_DIR, ASSETS_DIR
from constants import Constant
from event_system import apply_events, next_event_change

log = logging.getLogger('__main__')

__game_config = json.load(open(os.path.join(CONFIG_DIR, "main.json"), 'r', encoding='utf-8'))
__rotation = json.load(open(os.path.join(CONFIG_DIR, "shop_rotation.json"), 'r', encoding='utf-8'))
__goals = json.load(open(os.path.join(CONFIG_DIR, "goals.json"), 'r', encoding='utf-8'))
__goals_own_big_tiles = []
__shop_rotation_refresh = None
__animals = {}

# grab server settings
from server_config import get_server_config

# Since we use mega patches now, better to make sure any old patches don't load as they will load after and will mess things up!
patch_ignore = [ 
	"dragon_boss_fix",
	"graveyard",
	"level_up_tips",
	"mission_goals",
	"missions_0_1",
	"new_daily_bonus",
	"soulmixer_temp",
	"unit_patch",
	"viral_offers",
	"viral_icons",
	"unit_collections",
	"soulmixer_powerup_incremented_modified",
	"soulmixer_items_data",
	"soulmixer_item",
	"3-unit_fusion",
	"fusion_output"
]

def get_event_data(event_id):
	events = __game_config["collect_game"]
	for ev in events:
		event = events[ev]
		if event["id"] == event_id:
			return event
	return None

def get_event_offer(event_id):
	events = __game_config["viral_offers"]
	for ev in events:
		event = events[ev]
		if event["id"] == event_id:
			return event
	return None

def ts_to_date(ts):
	return datetime.datetime.utcfromtimestamp(ts).strftime('%Y-%m-%d')

def date_to_ts(date_str):
	return int(datetime.datetime.strptime(date_str, "%m-%d-%Y").replace(tzinfo=datetime.timezone.utc).timestamp())

def remove_duplicate_items():
	indexes = {}
	items = __game_config["items"]
	num_duplicate = 0

	while True:
		index = 0
		duplicate = False
		for item in items:
			if item["id"] in indexes:
				del items[indexes[item["id"]]]
				indexes.clear()
				duplicate = True
				num_duplicate += 1
				break

			indexes[item["id"]] = index
			index += 1

		if duplicate:
			continue
        
		if num_duplicate:
			log.info(f" * Removed {num_duplicate} duplicate items from config patches")
		break

def apply_config_patch(filename):
	fname = os.path.basename(filename).split(".")[0]
	if fname.lower() not in patch_ignore:
		patch = json.load(open(filename, 'r', encoding='utf-8'))
		jsonpatch.apply_patch(__game_config, patch, in_place=True)
		log.info(f" * Patch applied: {fname}")

def load_content_goals():
	# Extra goal chains from config/content/goals_*.json, played after the original goals
	content_dir = os.path.join(CONFIG_DIR, "content")
	if not os.path.isdir(content_dir):
		return
	known = {goal["id"] for goal in __goals}
	for fname in sorted(os.listdir(content_dir)):
		if not (fname.startswith("goals_") and fname.endswith(".json")):
			continue
		try:
			pack = json.load(open(os.path.join(content_dir, fname), 'r', encoding='utf-8'))
		except ValueError:
			log.info(f" * Invalid goal pack: {fname}")
			continue
		added = 0
		for goal in pack.get("goals", []):
			if goal["id"] in known:
				log.info(f" * [{fname}] Goal id {goal['id']} already exists, skipped")
				continue
			__goals.append(goal)
			known.add(goal["id"])
			added += 1
		log.info(f" * Goal pack: {pack.get('name', fname)} ({added} goals)")

def apply_goals():
	load_content_goals()
	__game_config["goals"] = __goals

	images = __game_config["images"]

	# tell client to load any missing goal images
	for goal in __goals:
		img = goal["image"]
		char = goal["characters"]

		if img != "none" and img not in images:
			images[img] = ""
		if char != "none" and char not in images:
			images[char] = ""

		if goal["types"] == "own_big_tiles":
			__goals_own_big_tiles.append(goal)

# because the way this is done sucks we have to do redefine this here
def get_item(item_id):
	item_id = str(item_id)
	for item in __game_config["items"]:
		if item_id == item["id"]:
			return item
	return None

# config refresh
__next_event_change = None
__config_generation = 0

def config_generation():
	# changes every time the config content changes (shop rotation, darts, events)
	return __config_generation

def config_refresh(ts):
	global __next_event_change, __config_generation
	if ts >= __shop_rotation_refresh:
		apply_shop_rotation(ts, True)
		refresh_darts(get_game_config(), ts)
		apply_events(ts)
		__next_event_change = next_event_change(ts)
		__config_generation += 1
	elif __next_event_change is not None and ts >= __next_event_change:
		apply_events(ts)
		__next_event_change = next_event_change(ts)
		__config_generation += 1

def _cost_str(t):
	types = {
		"c": "cash",
		"g": "gold",
		"w": "wood",
		"f": "food",
		"s": "stone",
		"x": "xp",
		"p": "potion(s)"
	}
	if t in types:
		return types[t]
	return ""

def _output_shop_factions():
	factions = __rotation["factions"]
	for faction in factions:
		log.info(f"**{faction}**")
		for item_id in factions[faction]:
			item = get_item(item_id)
			if not item:
				continue

			name = item["name"]
			cost = item["cost"]
			cost_type = _cost_str(item["cost_type"])
			log.info(f"{name} [{cost} {cost_type}]")
		log.info("")

def clear_shop_rotation():
	factions = __rotation["factions"]
	for faction in factions:
		for item_id in factions[faction]:
			item = get_item(item_id)
			if not item:
				continue

			item["in_store"] = "0"

def apply_shop_rotation(ts, refresh = False):
	if refresh:
		log.info(" [+] Refreshing shop rotation...")
	else:
		log.info(" [+] Setting up shop rotation...")

	clear_shop_rotation()

	_rng = random.getstate()

	__settings = get_server_config()["shop"]

	seconds_interval = int(__settings["rotation_hours"] * 3600)
	seed = ts // seconds_interval
	next_expiration_ts = (seed + 1) * seconds_interval
	next_expiration_date = ts_to_date(next_expiration_ts)
	global __shop_rotation_refresh
	__shop_rotation_refresh = next_expiration_ts
	__game_config["globals"]["LIMITED_EDITION_EXPIRATION"] = next_expiration_date
	random.seed(seed)
	log.info(f" * Shop: RNG seed = {seed}")
	log.info(f" * Shop: Limited Items will expire on {next_expiration_date}")

	# halloween settings
	spooktober = __settings["spooktober"]
	now = datetime.datetime.today()
	is_spooktober = now.month == 10 and now.day == 31

	factions = __rotation["factions"]

	if __settings["full_random"]:
		max_items = __settings["max_items_full_random"]

		all_items = []
		for name in factions:
			if spooktober and name == "Halloween":
				log.info("skipped halloween")
				continue
			for item in factions[name]:
				
				all_items.append(item)

		random.shuffle(all_items)
		max_items = min(len(all_items), max_items)
		idx = 0
		while idx < max_items:
			item = get_item(all_items[idx])
			idx += 1
			if not item:
				continue

			item["in_store"] = "1"

		if spooktober and is_spooktober:
			for item_id in factions["Halloween"]:
				item = get_item(item_id)
				if not item:
					continue

				item["in_store"] = "1"
			log.info(" * Shop: Faction Halloween is now available!")

		log.info(f" * Shop: Enabled {max_items} random things in shop!")
	else:
		faction_names = list(factions.keys())
		random.shuffle(faction_names)
		if spooktober:
			# Remove halloween from rotation, it's always picked for halloween anyway
			faction_names.remove("Halloween")
		
		max_factions = min(__settings["max_factions"], len(faction_names))
		chosen = []

		if spooktober and is_spooktober:
			# Always enable halloween on halloween
			max_factions -= 1
			chosen.append("Halloween")

		while max_factions > 0:
			chosen.append(faction_names[0])
			del faction_names[0]
			max_factions -= 1

		for f in chosen:
			log.info(f" * Shop: Faction {f} is now available!")
			for item_id in factions[f]:
				item = get_item(item_id)
				if not item:
					continue

				item["in_store"] = "1"
				
	if "always_enabled" in __settings:
		force_enable = __settings["always_enabled"]
		for name in force_enable:
			if name in factions:
				log.info(f" * Shop: FORCE-ENABLED Faction {name}!")
				for item_id in factions[name]:
					item = get_item(item_id)
					if not item:
						continue

					item["in_store"] = "1"

	random.setstate(_rng)

def _scaled(value, factor):
	# scale a config number, keeping its type (numbers are often stored as strings)
	try:
		num = float(value)
	except (TypeError, ValueError):
		return value
	out = num * factor
	out = int(round(out)) if float(out).is_integer() or abs(out) >= 10 else round(out, 2)
	return str(out) if isinstance(value, str) else out

def apply_gameplay(speed, harvest):
	# speed: production and training go `speed` times faster
	# harvest: production buildings give `harvest` times more resources
	speed = max(1.0, min(10.0, float(speed)))
	harvest = max(1.0, min(10.0, float(harvest)))
	if speed == 1 and harvest == 1:
		return
	for item in __game_config["items"]:
		producer = item.get("type") == "b" and float(item.get("collect") or 0) > 0
		if speed != 1:
			for key in ("training_time", "sm_training_time"):
				if item.get(key):
					item[key] = _scaled(item[key], 1 / speed)
			if producer and float(item.get("activation") or 0) > 0:
				item["activation"] = _scaled(item["activation"], 1 / speed)
		if harvest != 1 and producer:
			item["collect"] = _scaled(item["collect"], harvest)
	log.info(f" * Gameplay: speed x{speed:g}, harvest x{harvest:g}")

LAND_GRID_SIZE = 5			# the map is a 5 x 5 grid of plots, numbered 1..25
LAND_CENTER_PLOT = 13

def apply_lands(neighbors_required):
	# land expansions: the 8 original plots, then the Frontier (config/content/lands_*.json)
	prices = __game_config["expansion_prices"]
	content_dir = os.path.join(CONFIG_DIR, "content")
	max_prices = LAND_GRID_SIZE * LAND_GRID_SIZE - 1
	if os.path.isdir(content_dir):
		for fname in sorted(os.listdir(content_dir)):
			if not (fname.startswith("lands_") and fname.endswith(".json")):
				continue
			try:
				pack = json.load(open(os.path.join(content_dir, fname), 'r', encoding='utf-8'))
			except ValueError:
				log.info(f" * Invalid land pack: {fname}")
				continue
			added = 0
			for price in pack.get("expansion_prices", []):
				if len(prices) >= max_prices:
					break
				prices.append({"coins": int(price["coins"]), "cash": int(price["cash"]), "neighbors": int(price.get("neighbors", 0))})
				added += 1
			log.info(f" * Land pack: {pack.get('name', fname)} ({added} plots)")
	if not neighbors_required:
		# a single player has no real neighbours: without this, only the first expansion can be bought
		for price in prices:
			price["neighbors"] = 0
	log.info(f" * Lands: {len(prices) + 1} plots" + ("" if neighbors_required else ", no neighbours required"))

def apply_server_config():
	apply_lands(bool(get_server_config().get("lands", {}).get("neighbors_required", False)))
	gameplay = get_server_config().get("gameplay", {})
	apply_gameplay(os.environ.get("SE_GAME_SPEED", gameplay.get("speed", 1)), os.environ.get("SE_HARVEST", gameplay.get("harvest", 1)))
	__game_config["globals"]["PVP_TIMER_SECONDS"] = int(get_server_config()["pvp"]["time_limit_minutes"] * 60)
	cap_mult = max(1, min(10000, int(get_server_config()["pvp"]["resource_cap_multiplier"])))

	data = __game_config["globals"]["PVP_MAX_RESOURCES"]
	for key in data:
		amount = data[key]
		amount["g"] = str(int(amount["g"]) * cap_mult)

def apply_patches():
	log.info(" [+] Applying config patches...")

	patches = os.listdir(CONFIG_PATCH_DIR)
	patches.sort()

	for patch_file in patches:
		if patch_file.endswith(".json"):
			f = os.path.join(CONFIG_PATCH_DIR, patch_file)
			apply_config_patch(f)

	apply_goals()
	num = len(__game_config["goals"])
	log.info(f" * Loaded {num} goals")

def apply_mods():
	log.info(" [+] Applying mods...")
	if os.path.exists(MODS_DIR + "/mods.txt"):
		with open(MODS_DIR + "/mods.txt", "r", encoding='utf-8') as f:
			lines = f.readlines()
			f.close()

		for line in lines:
			mod = line.strip()
			if mod.startswith("#"):
				continue
			if mod != "":
				mod.replace(".json", "")
				mod_path = f"{MODS_DIR}/{mod}.json"
				if os.path.exists(mod_path):
					apply_user_mod(mod_path, mod, __game_config)

	remove_duplicate_items()

# Content packs of config/content/units_*.json (and saga_*.json, items_*.json): changes to existing items, by id.
# Used to make units that exist in the game files (with their graphics) available to players.
_CONTENT_UNIT_FIELDS = {
	"name", "race", "in_store", "cost", "cost_type", "cost_unit_cash", "xp", "min_level", "store_groups",
	"store_level", "attack", "defense", "life", "velocity", "attack_range", "attack_interval",
	"population", "training_time", "potion", "giftable", "new_item", "units_limit", "groups",
}

# The pack of config/content each new item comes from: {item id: (file name, era of the pack or None)}
_content_origins = {}

def get_content_origin(item_id):
	"""(file name, era) of the pack of config/content that adds the item, or None for an item of the game."""
	return _content_origins.get(str(item_id))

def _apply_content_new_items(entries, by_id, fname, era=None):
	# new items, each a copy of an existing item ("from") with its own fields ("set"):
	# new creatures (their graphics made by tools/make_creature.py) and new islands
	added = 0
	for entry in entries:
		new_id = str(entry["id"])
		if new_id in by_id:
			log.info(f" * [{fname}] Item id {new_id} already exists, skipped")
			continue
		base = by_id.get(str(entry["from"]))
		if not base:
			log.info(f" * [{fname}] Item {new_id}: unknown item {entry['from']} to copy, skipped")
			continue
		item = dict(base)
		for key in entry.get("unset", []):
			item.pop(key, None)
		for key, value in entry.get("set", {}).items():
			item[key] = str(value) if isinstance(base.get(key), str) else value
		item["id"] = new_id
		img = item.get("img_name", "")
		if item.get("type") == "u" and not os.path.isfile(os.path.join(ASSETS_DIR, "buildingsprites", f"{img}.swf")):
			log.info(f" * [{fname}] Item {new_id}: no sprite {img}.swf, skipped")
			continue
		__game_config["items"].append(item)
		by_id[new_id] = item
		_content_origins[new_id] = (fname, era)
		projectile = entry.get("projectile")
		if projectile and os.path.isfile(os.path.join(ASSETS_DIR, "fx", f"{projectile}.swf")):
			# the weapon of the unit (an effect of assets/fx): tools/patch_client_projectiles.py
			__game_config["globals"].setdefault("SE_PROJECTILES", {})[new_id] = projectile
		elif projectile:
			# never a missing effect: the client would fail at each frame of the battle
			log.info(f" * [{fname}] Item {new_id}: no effect {projectile}.swf, it shoots arrows")
		added += 1
	return added

# Shapes of the ground of an island ("tiles" of an isle: a name or 25 frames, row by row), for the
# grounds with shores (desert, ice, jungle, mineral): 3 inside, 5 sea, 6/7/8/9 shore at the
# top/bottom/left/right, 10/11/12/13 corners (top-left, top-right, bottom-left, bottom-right).
ISLE_SHAPES = {
	# the island fills the map, a beach all around
	"coast": [10, 6, 6, 6, 11, 8, 3, 3, 3, 9, 8, 3, 3, 3, 9, 8, 3, 3, 3, 9, 12, 7, 7, 7, 13],
}

# Adventure islands of config/content/saga_*.json ("isles"), in the map of the quests.
# The client (tools/patch_client_isles.py) reads globals.SE_ISLES; the rewards stay on the server.
_content_isles = {}

def _apply_content_isles(isles, by_id, fname):
	from bundle import QUESTS_DIR
	g = __game_config["globals"]
	added = 0
	for isle in isles:
		quest = str(isle["quest"])
		island = str(isle["island"])
		if quest in g["ISLE_ORDER"]:
			log.info(f" * [{fname}] Quest {quest} already in the map, skipped")
			continue
		# the quest id must also be in engine.quest_ids (the server answers its map and keeps its stars)
		if island not in by_id or not os.path.isfile(os.path.join(QUESTS_DIR, f"{quest}.save.json")):
			log.info(f" * [{fname}] Quest {quest}: unknown island item {island} or no map villages/quests/{quest}.save.json, skipped")
			continue
		cfg = g.setdefault("SE_ISLES", {"list": [], "island": {}, "requires": {}, "quest": {}, "ids": []})
		cfg["list"].append([quest, int(island), int(isle["x"]), int(isle["y"])])
		cfg["ids"].append(quest)
		cfg["island"][island] = quest
		if isle.get("requires"):
			cfg["requires"][quest] = str(isle["requires"])
		cfg["quest"][quest] = [int(isle.get("class", 2)), int(isle["text"]), int(island)]
		if isle.get("terrain"):  # a ground of the client (Constants.ID_LAND_*): "ID_LAND_HIELO" for ice
			cfg["quest"][quest].append(str(isle["terrain"]))
		tiles = isle.get("tiles")
		if isinstance(tiles, str):
			tiles = ISLE_SHAPES.get(tiles)
		if tiles and len(tiles) == 25:  # frames of the 5 x 5 big tiles of the ground: tools/patch_client_shores.py
			cfg.setdefault("tiles", {})[quest] = [int(t) for t in tiles]
		g["ISLE_ORDER"].append(quest)
		# the page of the map of the quests the island is on (723 pixels each): an image the client
		# loads only if the config lists it (the eighth page: tools/patch_client_quest_pages.py)
		__game_config["images"].setdefault(f"quests_manager_img_{int(isle['x']) // 723 + 1}.jpg", "")
		# the client locks an island while the islands before it in ISLE_ORDER are not won:
		# these are locked by their level and by "requires" (checked by the patched client)
		g["UNLOCKED_FOREVER_QUESTS"].append(quest)
		if isle.get("min_level"):
			g["QUESTS_MIN_LEVELS"][quest] = int(isle["min_level"])
		_content_isles[quest] = isle
		added += 1
	return added

def get_content_isle(quest_id):
	"""The island of config/content of a quest id (its rewards...), or None."""
	return _content_isles.get(str(quest_id))

def apply_content_units():
	content_dir = os.path.join(CONFIG_DIR, "content")
	if not os.path.isdir(content_dir):
		return
	by_id = {str(item["id"]): item for item in __game_config["items"]}
	for fname in sorted(os.listdir(content_dir)):
		if not (fname.startswith(("units_", "saga_", "items_")) and fname.endswith(".json")):
			continue
		try:
			pack = json.load(open(os.path.join(content_dir, fname), 'r', encoding='utf-8'))
		except ValueError:
			log.info(f" * Invalid unit pack: {fname}")
			continue
		new_items = _apply_content_new_items(pack.get("new_items", []), by_id, fname, pack.get("era"))
		if new_items:
			log.info(f" * New items: {pack.get('name', fname)} ({new_items} items)")
		isles = _apply_content_isles(pack.get("isles", []), by_id, fname)
		if isles:
			log.info(f" * New islands: {pack.get('name', fname)} ({isles} quests)")
		_apply_content_strings(pack.get("strings", []), fname)
		_apply_content_collections(pack.get("collections", []), by_id, fname)
		_apply_content_unit_packs(pack.get("unit_packs", []), by_id, fname)
		changed = 0
		for entry in pack.get("units", []):
			item = by_id.get(str(entry["id"]))
			if not item:
				log.info(f" * [{fname}] Unknown item id {entry['id']}, skipped")
				continue
			for key, value in entry.get("set", {}).items():
				if key not in _CONTENT_UNIT_FIELDS:
					log.info(f" * [{fname}] Field {key} cannot be changed, skipped")
					continue
				# keep the config's own type for each field (most numbers are strings)
				item[key] = str(value) if isinstance(item.get(key), str) else value
			changed += 1
		if changed or "units" in pack:
			log.info(f" * Unit pack: {pack.get('name', fname)} ({changed} units)")

def apply_content_strings():
	# "strings" of the other content files (units_*.json apply their own)
	content_dir = os.path.join(CONFIG_DIR, "content")
	if not os.path.isdir(content_dir):
		return
	for fname in sorted(os.listdir(content_dir)):
		if fname.startswith("units_") or not fname.endswith(".json"):
			continue
		try:
			pack = json.load(open(os.path.join(content_dir, fname), 'r', encoding='utf-8'))
		except ValueError:
			continue
		if isinstance(pack, dict) and pack.get("strings"):
			_apply_content_strings(pack["strings"], fname)

def _apply_content_strings(strings, fname):
	# new localization strings (English text, translated by config/lang)
	existing = {s["name"]: s for s in __game_config["localization_strings"]}
	ids = {str(s.get("id")) for s in __game_config["localization_strings"]}
	for entry in strings:
		if entry["name"] in existing:
			existing[entry["name"]]["text"] = entry["text"]
		elif str(entry["id"]) in ids:
			log.info(f" * [{fname}] String id {entry['id']} already used, skipped")
		else:
			__game_config["localization_strings"].append({"id": str(entry["id"]), "name": entry["name"], "text": entry["text"]})
			ids.add(str(entry["id"]))

def _units_exist(units, by_id, fname, what):
	missing = [u for u in units if str(u) not in by_id or by_id[str(u)]["type"] != "u"]
	if missing:
		log.info(f" * [{fname}] {what}: unknown units {missing}, skipped")
	return not missing

def _has_thumbnail(item):
	# the collection window shows assets/buildingthumbs/<img_name>.jpg (some files of the game are empty)
	folder = os.path.join(ASSETS_DIR, "buildingthumbs")
	if not os.path.isdir(folder):
		return True
	path = os.path.join(folder, f"{item.get('img_name')}.jpg")
	return os.path.isfile(path) and os.path.getsize(path) > 0

def _apply_content_collections(collections, by_id, fname):
	# new unit collections (Gifts > Units in the game)
	categories = __game_config["units_collections_categories"]
	used = {u for c in categories.values() for u in c["units"]}
	for col in collections:
		cid = str(col["category_id"])
		if cid in categories:
			log.info(f" * [{fname}] Collection {cid} already exists, skipped")
			continue
		if not _units_exist(col["units"], by_id, fname, f"collection {cid}"):
			continue
		blank = [u for u in col["units"] if not _has_thumbnail(by_id[str(u)])]
		if blank:
			log.info(f" * [{fname}] Collection {cid}: units {blank} have no picture, skipped")
			continue
		twice = used.intersection(col["units"])
		if twice:
			log.info(f" * [{fname}] Collection {cid}: units {sorted(twice)} are already in a collection, skipped")
			continue
		categories[cid] = col
		used.update(col["units"])

_UNIT_PACK_FIELDS = {
	"name", "banner", "img", "tooltip", "description", "data", "price", "max_purchable",
	"pack_category", "custom", "carrusel", "in_store", "min_level", "store_order",
}

def _apply_content_unit_packs(packs, by_id, fname):
	# changes to the unit packs of the store (Build > Unit Packs), by pack id
	unit_packs = {p["id"]: p for p in __game_config["unit_packs"]}
	for entry in packs:
		target = unit_packs.get(entry["id"])
		if not target:
			log.info(f" * [{fname}] Unknown unit pack {entry['id']}, skipped")
			continue
		if "custom" in entry and not _units_exist([c["id"] for c in entry["custom"]], by_id, fname, f"unit pack {entry['id']}"):
			continue
		for key, value in entry.items():
			if key in _UNIT_PACK_FIELDS:
				target[key] = value

def check_unit_packs():
	log.info(" [+] Checking Unit Packs...")
	unit_packs = __game_config["unit_packs"]
	for pack in unit_packs:
		if "custom" in pack:
			duplicates = []
			custom = pack["custom"]
			num = len(custom)
			idx = 0
			while idx < num:
				if custom[idx]["id"] in duplicates:
					uid = custom[idx]["id"]
					pack_id = pack["id"]
					log.info(f" * Duplicate found: id={uid} in pack id={pack_id}")
					del custom[idx]
					num -= 1
					continue
				
				duplicates.append(custom[idx]["id"])
				idx += 1

def grab_animals():
	animal_subcats = [ 74, 75, 88 ]
	for item in __game_config["items"]:
		subcat = item["subcat_functional"]
		if int(subcat) in animal_subcats:
			if subcat not in __animals:
				__animals[str(subcat)] = []
			__animals[str(subcat)].append(int(item["id"]))

# do it
_ts = int(time.time())
apply_patches()
apply_mods()
apply_content_units()
apply_content_strings()
check_unit_packs()
apply_shop_rotation(_ts)
from darts import refresh_darts
refresh_darts(__game_config, _ts)
apply_events(_ts)
__next_event_change = next_event_change(_ts)
apply_server_config()
grab_animals()



# access functions
items_dict_id_to_items_index = {int(item["id"]): i for i, item in enumerate(__game_config["items"])}

def get_game_config():
	return __game_config

def get_animals():
	return __animals

def game_config():
	return get_game_config()

def get_item_from_id(id: int):
	items_index = items_dict_id_to_items_index[int(id)] if int(id) in items_dict_id_to_items_index else None
	return __game_config["items"][items_index] if items_index is not None else None
	
def get_items_with_subcat(subcat: int):
	result = []
	for item in __game_config["items"]:
		if int(item["subcat_functional"]) == subcat:
			result.append(item)
	return result

def get_si_info(item_id):
	for si in __game_config["social_items"]:
		if si["id"] == item_id:
			return si
	return None

def get_time_machine_packet(idx):
	packets = __game_config["globals"]["TIME_MACHINE"]
	if idx >= 0 and idx < len(packets):
		return packets[idx]

	return None

def get_offer_pack_id(pack_id):
	offers = __game_config["offer_packs"]
	for pack in offers:
		if pack["id"] == pack_id:
			return pack
	return None

def get_unit_pack(pack_id):
	packs = __game_config["unit_packs"]
	for pack in packs:
		if pack["id"] == pack_id:
			return pack
	return None

def get_recruitment_prize(prize_id):
	prizes = __game_config["recruitment_prices"]
	for prize in prizes:
		if prize["id"] == prize_id:
			return prize
	return None

def get_collection_reward(collection_id):
	rewards = __game_config["globals"]["COLLECTION_REWARDS"]
	if collection_id <= 0 or collection_id >= len(rewards):
		return None
	return rewards[collection_id]

def get_spell(spell_id):
	spells = __game_config["magics"]
	for spell in spells:
		if spell["id"] == spell_id:
			return spell
	return None

def get_mission(goal_id):
	missions = __game_config["missions"]
	for m in missions:
		if m["id"] == goal_id:
			return m
	return None

def get_goal(goal_id):
	goals = __game_config["goals"]
	for m in goals:
		if m["id"] == goal_id:
			return m
	return None

def get_hellforge_item(item_id):
	items = __game_config["collect_game_items"]
	for it in items:
		item = items[it]
		if item["id"] == item_id:
			return item
	return None

def get_daily_bonus(day):
	for data in __game_config["daily_bonus"]:
		if data["reward_day"] == day:
			return data
	return None

def get_blacksmith_id():
	return int(get_items_with_subcat(Constant.SUBCATFUNC_BUILDING_BLACKSMITH)[0]["id"])

def get_university_id():
	return int(get_items_with_subcat(Constant.SUBCATFUNC_BUILDING_UNIVERSITY)[0]["id"])

def get_own_big_tiles_goals():
	return __goals_own_big_tiles