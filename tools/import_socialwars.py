"""Imports content of Social Wars (github.com/AcidCaos/socialwarriors) into the game.

Both games run on the same engine: a sprite of Social Wars plays in our client as it is (same
symbol structure, same animations). The import gives every item a new id (30000 + its id in
Social Wars: the ids of the two games overlap) and the fields of our config:

- prices: one resource (cost, cost_type) instead of several (costs). Both games price in the
  same units (Academy I and Barracks I both cost 125 wood): a building keeps its price, steel
  becomes stone; a unit costs the sum of its resources in gold (Social Empires units cost
  gold), or its cash price;
- levels: the content arrives after the saga of the Eclipse (level 40): a level of Social Wars
  L becomes 40 + 0.6 L;
- groups (melee/ranged, size, speed) and flying, from the unit;
- the weapon: our client gives a hard-coded projectile to each unit id, an arrow to the others.
  The weapon of each unit is read in the client of Social Wars (its registry of unit
  delegates: projectile of the delegate of the unit), its effect is copied to assets/fx and
  the item gets "projectile" (globals.SE_PROJECTILES: tools/patch_client_projectiles.py).
  Effects whose name exists in our game with another picture get a new name (p.swCannon).

What is imported (LEGION): the training buildings of the army of Social Wars (academies,
garages, hangars, factories) and the unit each one trains: in our game a training building
trains one unit (trains), as in Social Wars (trains_ids). They are sold in the Army tab of the
store, after the buildings of the game (display_order 100+), line by line. The units keep their names (the items of the game are not translated).

What is imported (DEFENSES, DECORATIONS): the defenses of the Steel Era, in the Defense tab
(turrets 21, walls 22, fortresses 23, bunkers 24), and decorations (trees, flowers, flags,
statues, others). A turret, a fortress or a bunker that attacks in Social Wars keeps its
attack, range and weapon (globals.SE_PROJECTILES, read by the towers with
tools/patch_client_tower_projectiles.py). Social Wars draws the laser and the electric
turrets with beams (no flight), our towers with projectiles: they shoot p.laserBlue and the
lightning of our game. The turrets and the wall of the enemy (ENEMY_DEFENSES) are not sold:
the maps of the quests use them.

Writes:
  assets/buildingsprites/<img>.swf, assets/buildingthumbs/<img>.jpg (drawn from the sprite when Social
  Wars has no thumbnail), assets/fx/<effect>.swf
  config/content/units_steel_legion.json, config/content/items_steel_era.json (new_items,
  loaded by get_game_config.py)

Usage: python tools/import_socialwars.py <socialwarriors folder>
"""
import json
import os
import shutil
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from avm2 import abc_blocks, disassemble, ints  # noqa: E402
from make_creature import rename_abc, rename_symbols  # noqa: E402
from patch_client_lands import Abc, abc_offset, read_swf, tags  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ID_OFFSET = 30000
CLIENT = "assets/flash/Debug_1.5.4.swf"  # the client of Social Wars that is not obfuscated
PACK = "config/content/units_steel_legion.json"

# training buildings of Social Wars (ids), by line
LEGION = [
	30, 41, 42, 143, 144,  # Academy I-V: Soldier I-V
	31, 43, 44, 141, 142,  # Bazooka Academy I-V
	38, 62, 63, 150, 151,  # Tank Academy I-V
	40, 64, 65,  # Jeep garage I-III
	54, 55, 56, 146, 147,  # Helicopter Hangar I-V
	37, 76, 77,  # Hangar I-III: Aircraft I-III
	145, 149, 148, 129, 130, 131, 82, 84, 85,  # mortar, antiaircraft, demolition, flamethrower...
	154, 155, 156, 157, 158, 159, 160, 161, 162, 168, 169, 170, 171, 172,  # crusaders and robo-soldiers
	276, 277, 278, 279, 280, 281, 282, 286, 288, 289, 290, 291, 292,  # space elves
	301, 284, 287, 283, 270, 269, 210,  # bots and mechs
]

# the weapon of a ranged unit the registry does not name, by group_type
DEFAULT_WEAPON = {"AIR_VEHICLE": "p.rocketM", "ROBOT": "p.laserBlue", "DRAGON": "p.laserBlue",
	"LONG_RANGE": "p.cannon", "LAND_VEHICLE": "p.missileM"}

# Army tab of the store: Infantry 31, Archers 32, Cavalry 33, Siege weapons 34, Specials 35;
# (subcategory of the training building, store_groups of the unit) by group_type of the unit:
# soldiers are infantry, bazookas and mortars shoot from afar, vehicles are the cavalry
SUBCATEGORY = {"SHORT_RANGE": ("31", "Infantry"), "MELEE": ("31", "Infantry"),
	"LONG_RANGE": ("32", "Archery"), "LAND_VEHICLE": ("33", "Cavalry"),
	"AIR_VEHICLE": ("35", "Specials"), "ROBOT": ("35", "Specials"), "DRAGON": ("35", "Specials")}

UNIT_BASE = "509"  # Spearman: the fields of a unit of our config
BUILDING_BASE = "38"  # Barracks I: the fields of a training building

DEFENSE_PACK = "config/content/items_steel_era.json"
# the defenses of Social Wars: kind -> (our item whose fields they take, subcategory of the
# Defense tab of the store, ids in Social Wars). Turrets and walls by line (I to V/VI), then the
# turrets and walls of the factions (orks, vikings, aliens, spiders, nebulars, space elves,
# Andromeda); bunkers are our refuges (they hold units) that also shoot, as in Social Wars
DEFENSES = {
	"turret": ("29", "21", [22, 57, 49, 39, 88, 87, 45, 46, 164, 165, 189, 185, 220, 221, 226, 227, 229, 230,
		245, 272, 294]),
	"wall": ("34", "22", [23, 24, 25, 78, 79, 166, 186, 222, 225, 228, 244, 271, 293]),
	"fortress": ("27", "23", [80, 81, 83, 205]),
	"bunker": ("151", "24", [50, 51, 52, 53, 201]),
}
# the weaker copies the maps of Social Wars give to the enemies: not sold, for the maps of the saga
ENEMY_DEFENSES = {"turret": [207, 208], "wall": [206]}
# Fortress I, II and III are a line, as our castles (in Social Wars II and III were not sold)
FORTRESS_LINE = {"80": "81", "81": "83"}
# decorations: subcategory of the Decorations tab (trees 41, flowers 42, flags 43, statues 44, others 45)
DECORATIONS = {
	"41": [92, 93, 94, 103, 196, 198, 231, 248],
	"42": [96, 97, 98, 100, 101, 102],
	"43": [152, 188],  # Robo flag, Powa Banna
	"44": [107, 136, 153, 187, 223, 275, 297],
	"45": [95, 104, 105, 106, 197, 224, 232, 252],
}
DECORATION_BASE = "117"  # Skeleton Statue
# the weapon of a building that shoots and that the registry does not name
DEFAULT_BUILDING_WEAPON = {"FORTRESS": "p.bulletBig", "BUNKER": "p.bulletBig", "TURRET": "p.bullet"}
# the beams of Social Wars (a ray drawn from the tower to its target: laser and Tesla turrets)
# have no flight: our towers shoot projectiles that fly to the target. A laser bolt (the shot
# of the robots) and the lightning of our Lightning Tower (an effect of the game) instead
BEAM_WEAPON = {"p.laser": "p.laserBlue", "p.electric": "p.lightning"}
OWN_EFFECTS = {"p.lightning"}


def new_id(sw_id):
	return ID_OFFSET + int(sw_id)


def level(sw_level):
	return 40 + round(0.6 * int(sw_level))


def first_img(item):
	return item["img_name"].split(",")[0].strip()


# ---------------------------------------------------------------- weapons

def weapons(sw_dir):
	"""{unit id: projectile name or None} from the registry of unit delegates of the client:
	registerDelegate(new SomeDelegate({pDef: ProjectileDefinition.X, ...}), Constants.ID_UNIT_A, ...)"""
	abcb = next(abc_blocks(os.path.join(sw_dir, CLIENT)))
	abc = Abc(abcb)
	I = ints(abcb)
	code = {b[2]: disassemble(abcb, abc, b, I) for b in abc.bodies}
	consts, names = {}, {}
	for ops in code.values():
		for (_, op0, a0), (_, op1, a1) in zip(ops, ops[1:]):
			if op1 != "initproperty" or not a1 or not isinstance(a1[0], str):
				continue
			if op0 in ("pushbyte", "pushshort", "pushint", "pushuint") and a1[0].startswith("ID_"):
				consts[a1[0]] = int(a0[0])
			elif op0 == "pushstring" and a1[0].startswith(("P_", "B_", "T_")):
				names[a1[0]] = a0[0]
	# ProjectileDefinition.X = new ProjectileDefinition(...).set({projectileID: ProjectilesNames.P_Y})
	pdefs = {}
	for ops in code.values():
		current = projectile = None
		for _, op, args in ops:
			if op == "findproperty":
				current, projectile = args[0], None
			elif op == "getproperty" and str(args[0]).startswith("P_") and projectile is None:
				projectile = args[0]
			elif op == "initproperty" and args[0] == current and projectile:
				pdefs[current] = projectile
	registry = max(code.values(), key=lambda ops: sum(1 for _, op, a in ops if a and a[0] == "registerDelegate"))
	out = {}
	k = 0
	while k < len(registry):
		if registry[k][1] == "findpropstrict" and registry[k][2] == ["registerDelegate"]:
			j = k + 1
			while not (registry[j][1] == "callpropvoid" and registry[j][2][0] == "registerDelegate"):
				j += 1
			projectile = None
			ids = []
			for _, op, args in registry[k + 1:j]:
				if op != "getproperty":
					continue
				name = args[0]
				if name in consts and name.startswith(("ID_UNIT", "ID_BUILDING")):
					ids.append(consts[name])
				elif projectile is None and str(name).startswith("P_"):
					projectile = names.get(name)
				elif projectile is None and name in pdefs:
					projectile = names.get(pdefs[name])
			for i in ids:
				out[str(i)] = projectile
			k = j
		k += 1
	return out


def copy_effect(sw_dir, name):
	"""Copies the effect p.<name>.swf to assets/fx; the name it has in our game."""
	src = os.path.join(sw_dir, "assets", "fx", f"{name}.swf")
	if not os.path.isfile(src):
		return None
	dst = os.path.join(ROOT, "assets", "fx", f"{name}.swf")
	if not os.path.isfile(dst):
		shutil.copyfile(src, dst)
		return name
	if open(src, "rb").read() == open(dst, "rb").read():
		return name
	# same name, another picture: p.cannon -> p.swCannon (class and symbol renamed)
	short = name.split(".", 1)[1]
	new_short = "sw" + short[0].upper() + short[1:]
	new = f"p.{new_short}"
	dst = os.path.join(ROOT, "assets", "fx", f"{new}.swf")
	if not os.path.isfile(dst):
		version, body = read_swf(src)
		out = bytearray()
		for code, tag_start, start, end in tags(body):
			if code is None:
				out += body[:end]
				continue
			payload = body[start:end]
			if code == 82:
				off = abc_offset(body, start, code) - start
				payload = payload[:off] + rename_abc(payload[off:], short, new_short)
			elif code == 76:
				payload = rename_symbols(payload, short, new_short)
			else:
				out += body[tag_start:end]
				continue
			out += struct.pack("<HI", (code << 6) | 0x3F, len(payload)) + payload
		with open(dst, "wb") as f:
			f.write(b"CWS" + bytes([version]) + struct.pack("<I", len(out) + 8) + zlib.compress(bytes(out), 9))
	return new


# ---------------------------------------------------------------- items

def cost(costs, unit):
	costs = json.loads(costs or "{}")
	if "c" in costs:
		return costs["c"], "c"
	if unit:
		return sum(costs.values()), "g"
	(kind, value), = costs.items()
	return value, {"o": "g"}.get(kind, kind)


def groups(u):
	ranged = int(u["attack_range"]) > 1
	pop = int(u["population"])
	size = "small" if pop <= 1 else "medium" if pop <= 3 else "big"
	vel = int(u["velocity"])
	speed = "slow" if vel <= 3 else "normal" if vel <= 5 else "fast"
	return f"{'ranged' if ranged else 'melee'} {size} {speed}"


def unit_entry(u, weapon):
	value, kind = cost(u["costs"], True)
	flying = u["group_type"] in ("AIR_VEHICLE", "DRAGON") or "ft_flying" in (u["properties"] or "")
	entry = {"id": new_id(u["id"]), "from": int(UNIT_BASE), "set": {
		"name": u["name"].strip(), "img_name": first_img(u), "in_store": 0,
		"cost": value, "cost_type": kind, "cost_unit_cash": int(u["cost_unit_cash"] or 1),
		"xp": max(int(u["xp"]), value // 10 if kind == "g" else 0),  # our units: a tenth of their price
		"min_level": level(u["min_level"]),
		"attack": int(u["attack"]), "defense": int(u["defense"]), "life": int(u["life"]),
		"velocity": int(u["velocity"]), "attack_range": int(u["attack_range"]),
		"attack_interval": int(u["attack_interval"]), "population": int(u["population"]),
		"groups": groups(u), "flying": 1 if flying else 0, "giftable": 0,
		"achievement": 0, "achievement_desc": "",
		"store_groups": SUBCATEGORY.get(u["group_type"], ("35", "Specials"))[1],
	}}
	if int(u["attack_range"]) > 1:
		entry["projectile"] = weapon or DEFAULT_WEAPON.get(u["group_type"], "p.bullet")
	return entry


def building_entry(b, unit, imported, order):
	value, kind = cost(b["costs"], False)
	up = b["upgrades_to"]
	return {"id": new_id(b["id"]), "from": int(BUILDING_BASE), "set": {
		"name": b["name"].strip(), "img_name": first_img(b), "in_store": 1,
		"cost": value, "cost_type": kind, "xp": int(b["xp"]), "min_level": level(b["min_level"]),
		"width": int(b["width"]), "height": int(b["height"]), "life": int(b["life"]),
		"trains": new_id(unit["id"]),
		"upgrades_to": new_id(up) if up in imported else 0,
		"subcategory_id": SUBCATEGORY.get(unit["group_type"], ("35", "Specials"))[0],
		"display_order": order,
		"giftable": 0, "achievement": 0, "achievement_desc": "",
	}}


def shooting(entry, b, weapon):
	"""The attack of a building that shoots (and its weapon: tools/patch_client_tower_projectiles.py)."""
	if int(b["attack"] or 0) <= 0:
		return entry
	entry["set"].update({"attack": int(b["attack"]), "attack_range": int(b["attack_range"]),
		"attack_interval": int(b["attack_interval"])})
	weapon = BEAM_WEAPON.get(weapon, weapon)
	entry["projectile"] = weapon or DEFAULT_BUILDING_WEAPON.get(b["group_type"], "p.bulletBig")
	return entry


def defense_entry(b, base, subcategory, order, imported, in_store, our):
	value, kind = cost(b["costs"], False)
	up = FORTRESS_LINE.get(b["id"], b["upgrades_to"])
	entry = {"id": new_id(b["id"]), "from": int(base), "set": {
		"name": b["name"].strip(), "img_name": first_img(b), "in_store": in_store,
		"cost": value, "cost_type": kind, "xp": int(b["xp"]), "min_level": level(b["min_level"]),
		"width": int(b["width"]), "height": int(b["height"]), "life": int(b["life"]),
		"attack": 0, "attack_range": 0, "attack_interval": 0,
		"unit_capacity": int(b["unit_capacity"] or 0), "trains": our["29"]["trains"],
		"upgrades_to": new_id(up) if up in imported and in_store else 0,
		"subcategory_id": subcategory, "display_order": order,
		"giftable": 0, "achievement": 0, "achievement_desc": "",
	}}
	return entry


def decoration_entry(b, subcategory, order):
	value, kind = cost(b["costs"], False)
	return {"id": new_id(b["id"]), "from": int(DECORATION_BASE), "set": {
		"name": b["name"].strip(), "img_name": first_img(b), "in_store": 1,
		"cost": value, "cost_type": kind, "xp": max(int(b["xp"]), value // 10 if kind == "g" else 0),
		"min_level": level(b["min_level"]), "width": int(b["width"]), "height": int(b["height"]),
		"life": max(100, int(b["life"])), "subcategory_id": subcategory, "display_order": order,
		"giftable": 0, "achievement": 0, "achievement_desc": "",
	}}


THUMB_SIZE = 90

# "era" of the packs: the encyclopedia (encyclopedia.py) groups their items under the Steel Era
ERA = "steel"


def make_thumbnail(img, unit):
	"""assets/buildingthumbs/<img>.jpg drawn from the sprite, for an item Social Wars has no thumbnail
	of (tools/render_creature.py): a unit seen close (head and shoulders, as the thumbnails of Social
	Wars), a building whole, on white. False if the sprite could not be rendered."""
	import tempfile
	from PIL import Image
	from render_creature import render
	with tempfile.TemporaryDirectory() as work:
		png = os.path.join(work, "render.png")
		# a building is drawn from its top corner down: higher on the stage, smaller
		if not (render(img, png) if unit else render(img, png, scale=0.5, x=250, y=200)):
			return False
		im = Image.open(png).convert("RGBA")
	im = im.crop(im.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox() or (0, 0) + im.size)
	w, h = im.size
	if unit and h > w * 0.8:
		side = int(w * 0.8)
		im = im.crop(((w - side) // 2, 0, (w - side) // 2 + side, side))
	thumb = Image.new("RGB", (THUMB_SIZE, THUMB_SIZE), (255, 255, 255))
	scale = (THUMB_SIZE - (0 if unit else 8)) / max(im.size)
	im = im.resize((max(1, round(im.size[0] * scale)), max(1, round(im.size[1] * scale))), Image.LANCZOS)
	thumb.paste(im, ((THUMB_SIZE - im.size[0]) // 2, (THUMB_SIZE - im.size[1]) // 2), im)
	thumb.save(os.path.join(ROOT, "assets", "buildingthumbs", f"{img}.jpg"), quality=90)
	return True


def copy_graphics(sw_dir, item):
	img = first_img(item)
	shutil.copyfile(os.path.join(sw_dir, "assets", "sprites", f"{img}.swf"),
		os.path.join(ROOT, "assets", "buildingsprites", f"{img}.swf"))
	thumb = os.path.join(sw_dir, "assets", "thumbs", f"{img}.jpg")
	ours = os.path.join(ROOT, "assets", "buildingthumbs", f"{img}.jpg")
	if os.path.isfile(thumb):
		shutil.copyfile(thumb, ours)
	elif not os.path.isfile(ours) and not make_thumbnail(img, item.get("type") == "u"):
		print(f"{img}: no thumbnail")


def main(argv):
	if not argv:
		print(__doc__)
		return 2
	sw_dir = argv[0]
	config = json.load(open(os.path.join(sw_dir, "config", "main.json"), encoding="utf-8"))
	by_id = {i["id"]: i for i in config["items"]}
	ours = {i["id"] for i in json.load(open(os.path.join(ROOT, "config", "main.json"), encoding="utf-8"))["items"]}
	weapon = weapons(sw_dir)
	imported = {str(b) for b in LEGION}
	units, buildings = [], []
	effects = {}

	def armed(entry):
		"""The weapon of the entry, copied to assets/fx (or no weapon: an arrow)."""
		if "projectile" in entry and entry["projectile"] not in OWN_EFFECTS:
			name = entry["projectile"]
			if name not in effects:
				effects[name] = copy_effect(sw_dir, name)
			if effects[name]:
				entry["projectile"] = effects[name]
			else:
				del entry["projectile"]
		return entry
	for bid in LEGION:
		b = by_id[str(bid)]
		u = by_id[b["trains_ids"]]
		for item in (b, u):
			if str(new_id(item["id"])) in ours:
				raise SystemExit(f"id {new_id(item['id'])} is already an item of the game")
		units.append(armed(unit_entry(u, weapon.get(u["id"]))))
		buildings.append(armed(shooting(building_entry(b, u, imported, 100 + len(buildings)), b, weapon.get(b["id"]))))
		copy_graphics(sw_dir, b)
		copy_graphics(sw_dir, u)
	pack = {
		"name": "The Steel Legion",
		"description": "The army of Social Wars (tools/import_socialwars.py): its training buildings and their units, "
			"after the saga of the Eclipse. Needs tools/patch_client_projectiles.py in the client.",
		"era": ERA,
		"new_items": buildings + units,
	}
	with open(os.path.join(ROOT, PACK), "w", encoding="utf-8") as f:
		json.dump(pack, f, indent="\t", ensure_ascii=False)
		f.write("\n")

	# the defenses and decorations of the Steel Era
	our = {i["id"]: i for i in json.load(open(os.path.join(ROOT, "config", "main.json"), encoding="utf-8"))["items"]}
	defended = {str(i) for kind in DEFENSES.values() for i in kind[2]}
	defenses, decorations = [], []
	for kind, (base, subcategory, ids) in DEFENSES.items():
		for i in ids + ENEMY_DEFENSES.get(kind, []):
			b = by_id[str(i)]
			if str(new_id(i)) in ours:
				raise SystemExit(f"id {new_id(i)} is already an item of the game")
			in_store = 0 if i in ENEMY_DEFENSES.get(kind, []) or b["id"] in FORTRESS_LINE.values() else 1
			entry = defense_entry(b, base, subcategory, 100 + len(defenses), defended, in_store, our)
			defenses.append(armed(shooting(entry, b, weapon.get(b["id"]))))
			copy_graphics(sw_dir, b)
	for subcategory, ids in DECORATIONS.items():
		for i in ids:
			b = by_id[str(i)]
			decorations.append(decoration_entry(b, subcategory, 100 + len(decorations)))
			copy_graphics(sw_dir, b)
	pack = {
		"name": "The defenses of the Steel Era",
		"description": "Turrets, walls, fortresses, bunkers and decorations of Social Wars (tools/import_socialwars.py). "
			"Needs tools/patch_client_tower_projectiles.py in the client.",
		"era": ERA,
		"new_items": defenses + decorations,
	}
	with open(os.path.join(ROOT, DEFENSE_PACK), "w", encoding="utf-8") as f:
		json.dump(pack, f, indent="\t", ensure_ascii=False)
		f.write("\n")
	print(f"{DEFENSE_PACK}: {len(defenses)} defenses, {len(decorations)} decorations")

	renamed = {k: v for k, v in effects.items() if v and v != k}
	print(f"{PACK}: {len(buildings)} buildings, {len(units)} units; effects: {sorted(v for v in effects.values() if v)}"
		f"{'; renamed: ' + str(renamed) if renamed else ''}")
	missing = sorted(k for k, v in effects.items() if not v)
	if missing:
		print(f"effects not found (the units shoot arrows): {missing}")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
