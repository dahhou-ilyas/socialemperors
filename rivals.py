"""Rival lords: AI empires that make PVP work in a solo game.

In the original game, World > PVP finds another player around your level. A solo game
has nobody else (the Arthur villages are neighbours and are never attacked), so the search
always failed after the player had paid for it. The rivals of config/content/rivals.json
fill the PVP pool: each one is built once from a village layout, in the enemy/ folder of
the game data, then loaded like any enemy village. An attacked rival gets a shield for a
few hours (pvp.shield_hours_after_attack_pve), its resources come back over time, and the
honour points of each attack count for the player's honour rank.
"""
import copy
import logging
import os

from bundle import CONFIG_DIR, ENEMIES_DIR, VILLAGES_DIR
from get_game_config import get_game_config
from jsonio import load_json, write_json_atomic

log = logging.getLogger("__main__")

RIVALS_PATH = os.path.join(CONFIG_DIR, "content", "rivals.json")


def rival_resources(level):
	"""Gold and resources of a rival: what an attack can bring back grows with its level."""
	return {
		"coins": 20000 + 3000 * level,
		"food": 10000 + 1500 * level,
		"wood": 10000 + 1500 * level,
		"stone": 10000 + 1500 * level,
	}


def build_rival(rival, template, levels):
	village = copy.deepcopy(template)
	pid = str(rival["pid"])
	level = max(1, min(int(rival["level"]), len(levels)))
	info = village["playerInfo"]
	info.update({
		"pid": pid,
		"name": rival["name"],
		"pic": "",
		"default_map": 0,
		"map_names": [rival["name"]],
		"map_sizes": [0],
		"world_id": int(pid),
		"sp_ref_uid": int(pid),
	})
	village["maps"] = village["maps"][:1]
	_map = village["maps"][0]
	_map["level"] = level
	_map["xp"] = levels[level - 1]["exp_required"]
	_map.update(rival_resources(level))
	village["privateState"]["shieldEndTime"] = 0
	return village


def ensure_rivals():
	"""Create the rivals that are not in the enemy/ folder yet. Returns how many were created."""
	try:
		rivals = load_json(RIVALS_PATH)["rivals"]
	except (OSError, ValueError, KeyError) as e:
		log.warning(f"Rivals: cannot read {RIVALS_PATH}: {e}")
		return 0
	os.makedirs(ENEMIES_DIR, exist_ok=True)
	levels = get_game_config()["levels"]
	templates = {}
	created = 0
	for rival in rivals:
		path = os.path.join(ENEMIES_DIR, f"{rival['pid']}.save.json")
		if os.path.exists(path):
			continue
		name = rival["template"]
		try:
			if name not in templates:
				templates[name] = load_json(os.path.join(VILLAGES_DIR, name))
			write_json_atomic(path, build_rival(rival, templates[name], levels))
			created += 1
		except (OSError, ValueError, KeyError, IndexError) as e:
			log.warning(f"Rivals: {rival.get('name')} not created ({name}): {e}")
	if created:
		log.info(f"Rivals: {created} rival lords settled in PVP")
	return created
