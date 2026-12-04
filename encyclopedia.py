import os

from bundle import ASSETS_DIR
from get_game_config import get_content_origin, get_game_config

# Builds the data for the in-game encyclopedia (/encyclopedia):
# every unit and building of the game config with its stats and thumbnail, its era and where it comes from.

THUMBS_URL = "/default01.static.socialpointgames.com/static/socialempires/buildingthumbs/"

RACES = {
	"h": "Humains",
	"t": "Trolls",
	"a": "Merveilles",
	"e": "Monstres",
	"n": "Nature",
}

COST_TYPES = {
	"c": "cash",
	"g": "or",
	"w": "bois",
	"f": "nourriture",
	"s": "pierre",
	"x": "xp",
	"p": "potions",
}

# Eras: the items of the game are of the era of the empires; the packs of config/content with an "era"
# bring the items of another one (the Steel Era: the content of Social Wars, tools/import_socialwars.py).
ERAS = {
	"classic": "Social Empires",
	"steel": "Ère d'Acier",
}

# Where the new items come from (the pack of config/content), by kind of item; None: the pack's name
ORIGINS = {
	"units_steel_legion.json": {"unit": "Légion d'Acier", "building": "Légion d'Acier"},
	"items_steel_era.json": {"unit": "Défenses et décors", "building": "Défenses et décors"},
	"saga_rift.json": {"unit": "Envahisseurs de la Faille", "building": "Bases de la Faille"},
	"saga_eclipse.json": {"unit": "Saga de l'Éclipse", "building": "Saga de l'Éclipse"},
}

_cache = None


def _thumbnails():
	folder = os.path.join(ASSETS_DIR, "buildingthumbs")
	thumbs = {}
	if not os.path.isdir(folder):
		return thumbs
	for f in os.listdir(folder):
		name = os.path.splitext(f)[0].lower()
		thumbs.setdefault(name, f)
	return thumbs


def _categories(config):
	cats, subs = {}, {}
	for key, cat in config.get("categories", {}).items():
		if not isinstance(cat, dict):
			continue
		cats[str(cat.get("id", key))] = cat.get("name", "")
		for sub in cat.get("sub", []):
			subs[str(sub.get("id"))] = sub.get("name", "")
	return cats, subs


def _int(value):
	try:
		return int(float(value))
	except (TypeError, ValueError):
		return 0


def get_encyclopedia():
	global _cache
	if _cache is not None:
		return _cache

	config = get_game_config()
	thumbs = _thumbnails()
	cats, subs = _categories(config)

	entries = []
	for item in config["items"]:
		name = item.get("name", "").strip()
		if not name:
			continue
		img = item.get("img_name", "")
		thumb = thumbs.get(f"{item['id']}_{img}".lower()) or thumbs.get(img.lower())
		is_unit = item.get("type") == "u"
		kind = "unit" if is_unit else "building"
		pack, era = get_content_origin(item["id"]) or (None, None)
		entries.append({
			"id": _int(item["id"]),
			"name": name,
			"kind": kind,
			"era": era if era in ERAS else "classic",
			"origin": ORIGINS.get(pack, {}).get(kind, "") if pack else "",
			"race": item.get("race", "h"),
			"category": cats.get(str(item.get("category_id")), ""),
			"subcategory": subs.get(str(item.get("subcategory_id")), ""),
			"cost": _int(item.get("cost")),
			"cost_type": COST_TYPES.get(item.get("cost_type"), ""),
			"min_level": _int(item.get("min_level")),
			"attack": _int(item.get("attack")),
			"defense": _int(item.get("defense")),
			"life": _int(item.get("life")),
			"speed": _int(item.get("velocity")),
			"range": _int(item.get("attack_range")),
			"flying": item.get("flying") == "1",
			"size": f"{item.get('width', '1')}x{item.get('height', '1')}",
			"in_store": item.get("in_store") == "1",
			"img": (THUMBS_URL + thumb) if thumb else "",
		})

	entries.sort(key=lambda e: (e["race"], e["kind"], e["min_level"], e["name"]))
	# the origins of the items of each era but the first, in the order of ORIGINS
	order = [label for kinds in ORIGINS.values() for label in kinds.values()]
	origins = {}
	for e in sorted(entries, key=lambda e: order.index(e["origin"]) if e["origin"] in order else len(order)):
		if e["origin"] and e["era"] != "classic" and e["origin"] not in origins.setdefault(e["era"], []):
			origins[e["era"]].append(e["origin"])
	_cache = {"races": RACES, "race_order": list(RACES.keys()), "eras": ERAS, "era_order": list(ERAS.keys()),
		"origins": origins, "items": entries}
	return _cache
