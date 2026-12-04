"""Rival lords: AI empires that make PVP work in a solo game.

In the original game, World > PVP finds another player around your level. A solo game
has nobody else (the Arthur villages are neighbours and are never attacked), so the search
always failed after the player had paid for it. The rivals of config/content/rivals.json
fill the PVP pool: each one is built once from a village layout, in the enemy/ folder of
the game data, then loaded like any enemy village. An attacked rival gets a shield for a
few hours (pvp.shield_hours_after_attack_pve), its resources come back over time, and the
honour points of each attack count for the player's honour rank.

Event trophies: the Easter Dragon, the Ivory Challenge and the Night Forge give their dragon for
keys that only invited friends (or cash) filled, and the Hell's Forge horns came from invited
friends too: out of reach in a solo game. Each rival lord beaten during an event run now fills
one key (one horn on the Hell's Forge island), once per rival and per run.
"""
import copy
import logging
import os

from bundle import CONFIG_DIR, ENEMIES_DIR, VILLAGES_DIR
from get_game_config import get_game_config
from jsonio import load_json, write_json_atomic

log = logging.getLogger("__main__")

RIVALS_PATH = os.path.join(CONFIG_DIR, "content", "rivals.json")


_rival_pids = None


def is_rival(pid):
	global _rival_pids
	if _rival_pids is None:
		try:
			_rival_pids = {str(r["pid"]) for r in load_json(RIVALS_PATH)["rivals"]}
		except (OSError, ValueError, KeyError):
			_rival_pids = set()
	return str(pid) in _rival_pids


def rival_trophy(player, rival_pid, ts):
	"""A won attack on a rival lord: one key of each running event, once per rival and per run.

	Returns the ids of the event offers that got a key."""
	from engine import get_active_events, get_event_offer, get_hellforge_item, HELLFORGE_INVITE_ITEM
	state = player["privateState"]
	trophies = state.setdefault("rivalTrophies", {})
	given = []
	for offer_id in get_active_events(get_game_config(), ts):
		offer = get_event_offer(offer_id)
		data = state.get("viralOffers", {}).get(str(offer_id))
		if not offer or not isinstance(data, dict):
			continue
		run = trophies.get(str(offer_id))
		if not run or run.get("run") != offer["starts_at"]:
			run = trophies[str(offer_id)] = {"run": offer["starts_at"], "rivals": []}
		if str(rival_pid) in run["rivals"]:
			continue
		friends = data.setdefault("friends", [])
		if len(friends) >= offer["num_workers"]:
			continue
		friends.append("0")  # shown as a villager, like a key bought with cash
		if offer_id == 2:
			# Hell's Forge: the friends are the horns
			horn = state.get("collectGame", {}).get(str(HELLFORGE_INVITE_ITEM))
			item = get_hellforge_item(HELLFORGE_INVITE_ITEM)
			if horn is not None and item:
				horn["counter"] = min(item["required"], horn.get("counter", 0) + 1)
		run["rivals"].append(str(rival_pid))
		given.append(offer_id)
	return given


def rival_pic(pid):
	"""The portrait of a rival lord (a path under templates/, as in config/avatars.json), None for others."""
	try:
		rivals = load_json(RIVALS_PATH)["rivals"]
	except (OSError, ValueError, KeyError):
		return None
	for rival in rivals:
		if str(rival["pid"]) == str(pid):
			return rival.get("pic") or None
	return None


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
		"pic": rival.get("pic", ""),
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
