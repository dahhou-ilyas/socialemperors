"""Tournaments against the rival lords (World > Tournament).

The game client has a full tournament mode: the player picks a team of units and a formation,
joins a tournament of 4, and fights one match against each opponent on the arena map; the best
score wins the prize of the tournament (gold or cash and a unit). It needed the tournament
services of the original servers and other players, so it was closed ("under maintenance").

Here a tournament fills at once with three rival lords around the player's level
(config/content/rivals.json). Their teams are built from the player's own team, unit by unit,
with units of about the same strength (stronger or weaker by lord); their matches against each
other are played by the server, as the player plays theirs. When the player has played their
three matches the tournament ends: the best score wins, and the prize goes to the player's
inventory (the unit) and resources.

The weekly tournament (World > Tournament, the gold one) is played the same way against three lords,
and ranks the player's best tournament of the week against the twelve lords, whose best scores grow
day after day. When the week ends (Monday 00:00 UTC), the first ten places win the prize of their
place (gold and a dragon), given at the next visit to the storage and resources ("your reward will
appear soon in your storage").

State: privateState["_tournament"] (the tournament the player is in, None when none),
privateState["_weekly"] (the player's week: best score, its time, matches played).
"""
import copy
import json
import logging
import random

from engine import add_store_item, give_resource_type
from get_game_config import get_game_config
from jsonio import load_json

log = logging.getLogger("__main__")

STATE_KEY = "_tournament"
WEEKLY_KEY = "_weekly"
DAY = 86400
WEEK = 7 * DAY
# places of the weekly ranking that win a prize (TournamentManager.MAX_PLAYERS_WEEKLY_WINNERS)
WEEKLY_WINNERS = 10
# best tournament score of the lords at the end of a week, as a share of the most a tournament gives
WEEKLY_LORD_SCORES = (0.40, 0.93)
NUM_PLAYERS = 4
# strength of each lord's team, relative to the player's team
LORD_STRENGTHS = (0.75, 0.9, 1.05)
WEEKLY_STRENGTHS = (0.8, 0.9, 1.0)
# units that do not fight in an arena
GROUPS_NOT_FIGHTING = ("siege", "kamikaze", "worker", "pet", "cow", "sheep", "cart", "horse", "boar")
# formations 0-3 (classic, tortoise, assault, aggressive) are the player's, facing right; 4-7 are the
# same ones facing left, for the defending lords: the client places both sides with the same grid
NUM_FORMATIONS = 4
# score of a match (as the client counts it): points for a victory, and for each share (army alive, enemy destroyed)
POINTS_WIN = 50.0
POINTS_SHARE = 25.0
# the most a tournament gives: three matches of 100 points
WEEKLY_MAX_SCORE = (NUM_PLAYERS - 1) * (POINTS_WIN + 2 * POINTS_SHARE)


def _definitions():
	return get_game_config().get("tournament_type", {})


def _definition(type_id):
	return _definitions().get(str(type_id))


def _general_types():
	return [t for t, d in _definitions().items() if not int(d.get("weekly_tournaments") or 0)]


def _weekly_types():
	return [t for t, d in _definitions().items() if int(d.get("weekly_tournaments") or 0)]


def _items():
	return {str(i["id"]): i for i in get_game_config()["items"]}


def _strength(item):
	"""Damage per tick times life: how long a unit lasts and how hard it hits."""
	try:
		attack = max(1.0, float(item.get("attack") or 0))
		interval = max(1.0, float(item.get("attack_interval") or 50))
		return attack * 50.0 / interval * max(1.0, float(item.get("life") or 0))
	except (TypeError, ValueError):
		return 1.0


def _kind(item):
	"""Dragons, gods and colossi are counted apart by the client (TOURNAMENT_MAX_COMPLEX_UNITS)."""
	groups = (item.get("groups") or "").split()
	for kind in ("dragon", "god", "colossus"):
		if kind in groups:
			return kind
	return "unit"


def _team_candidates(items):
	"""Units a lord can field: fighting units of the player's armies, without siege engines."""
	not_allowed = {str(u) for u in get_game_config()["globals"].get("TOURNAMENT_UNITS_NOT_ALLOWED", [])}
	found = []
	for item_id, item in items.items():
		if item.get("type") != "u" or item_id in not_allowed or not item.get("img_name"):
			continue
		groups = (item.get("groups") or "").split()
		if any(g in GROUPS_NOT_FIGHTING for g in groups) or item.get("store_groups") == "Siege":
			continue
		try:
			if not float(item.get("attack") or 0) or not float(item.get("life") or 0):
				continue
		except (TypeError, ValueError):
			continue
		found.append((item_id, _kind(item), _strength(item)))
	return found


def _lord_team(team, factor, rng):
	"""A team of the size of `team`, each unit replaced by one of its kind of about `factor` times its strength."""
	items = _items()
	candidates = _team_candidates(items)
	result = []
	for unit in team:
		item = items.get(str(unit))
		if not item:
			continue
		target = _strength(item) * factor
		kind = _kind(item)
		same = [(u, st) for u, k, st in candidates if k == kind]
		close = [u for u, st in same if 0.8 * target <= st <= 1.2 * target]
		if not close:
			close = [u for u, st in same if 0.6 * target <= st <= 1.5 * target]
		# the units of the shop first: the armies the player knows
		in_store = [u for u in close if str(items[u].get("in_store")) == "1"]
		close = in_store or close
		# no unit like it (the strongest ones): the lord fields the same
		result.append(int(rng.choice(close)) if close else int(unit))
	return result


def _by_strength(team):
	"""The team, strongest unit first: the formations place the units by this order."""
	items = _items()
	return sorted(team, key=lambda u: -_strength(items[str(u)]) if str(u) in items else 0)


def _team_strength(team):
	items = _items()
	return sum(_strength(items[str(u)]) for u in team if str(u) in items) or 1.0


def _lords(level, rng, any_level=False):
	"""Three rival lords around `level` (any of them with any_level): (pid, name, level)."""
	try:
		rivals = load_json_rivals()
	except (OSError, ValueError, KeyError):
		rivals = []
	if not any_level:
		rivals = sorted(rivals, key=lambda r: abs(int(r["level"]) - level))[:NUM_PLAYERS]
	rng.shuffle(rivals)
	lords = [(str(r["pid"]), r["name"], int(r["level"])) for r in rivals[:NUM_PLAYERS - 1]]
	while len(lords) < NUM_PLAYERS - 1:
		n = len(lords) + 1
		lords.append((f"20009000{n}", f"Lord {n}", level))
	return lords


def load_json_rivals():
	from rivals import RIVALS_PATH
	return load_json(RIVALS_PATH)["rivals"]


def reward_index(type_id, ts):
	"""The prize of a tournament type, which changes every day."""
	definition = _definition(type_id)
	prizes = (definition or {}).get("prize") or [{}]
	return (int(ts // 86400) + int(type_id)) % len(prizes)


def _player_entry(uid, name, level, team, formation):
	return {
		"user_id": str(uid),
		"user_name": name,
		"level": int(level),
		"country": "",
		"team": list(team),
		"formation": int(formation or 0),
		"abandonned": 0,
		"matches": [],
	}


def _match(attacker, victim):
	return {
		"attacker_id": attacker["user_id"],
		"victim_id": victim["user_id"],
		"finished": False,
		"attacker_won": False,
		"attacker_points": 0,
		"date_started": 0,
		"date_finished": 0,
	}


def _find_match(tournament, attacker_id, victim_id):
	for p in tournament["players"]:
		if p["user_id"] == str(attacker_id):
			for m in p["matches"]:
				if m["victim_id"] == str(victim_id):
					return m
	return None


def _simulate(tournament, match, ts, rng):
	"""Plays a match between two lords: the stronger team wins more often.

	The score is the client's (TournamentIA.end, point type 0): 50 for a victory, plus up to 25 for the
	share of the army still alive and up to 25 for the share of the enemy army destroyed."""
	players = {p["user_id"]: p for p in tournament["players"]}
	attack = _team_strength(players[match["attacker_id"]]["team"])
	defence = _team_strength(players[match["victim_id"]]["team"])
	chance = attack / (attack + defence)
	won = rng.random() < chance
	if won:
		alive = min(1.0, max(0.05, (chance - 0.5) * 2 + rng.uniform(0.05, 0.5)))
		points = POINTS_WIN + POINTS_SHARE * alive + POINTS_SHARE
	else:
		destroyed = min(0.95, max(0.0, chance + rng.uniform(-0.3, 0.2)))
		points = POINTS_SHARE * destroyed
	match.update({
		"finished": True,
		"attacker_won": won,
		"attacker_points": float(round(points)),
		"date_started": ts,
		"date_finished": ts + rng.randint(90, 400),
	})


def _play_lords(tournament, uid, ts, rng, all_matches=False):
	"""The lords play one pending match each (all of them with all_matches)."""
	for p in tournament["players"]:
		if p["user_id"] == uid:
			continue
		pending = [m for m in p["matches"] if not m["finished"]]
		for m in (pending if all_matches else pending[:1]):
			_simulate(tournament, m, ts, rng)


def _score(player):
	return round(sum(float(m["attacker_points"] or 0) for m in player["matches"] if m["finished"]), 2)


def _time(player):
	return sum(int(m["date_finished"]) - int(m["date_started"]) for m in player["matches"] if m["finished"])


def ranking(tournament):
	"""User ids from first to last, as the client ranks them: best score, then shortest time."""
	return [p["user_id"] for p in sorted(tournament["players"], key=lambda p: (-_score(p), _time(p)))]


def winner(tournament):
	ranked = ranking(tournament)
	return ranked[0] if ranked else None


def honor_points(type_id):
	"""Honor of each place (config/patch/4-tournament.json: honor_points, shown on the leaderboard)."""
	try:
		return [int(h) for h in json.loads((_definition(type_id) or {}).get("honor_points") or "[]")]
	except (TypeError, ValueError):
		return []


def get_tournament(player):
	return player["privateState"].get(STATE_KEY)


def tournament_info(player, ts, uid=None):
	"""The data of get_tournament_info.php for this player."""
	tournament = get_tournament(player)
	data = copy.deepcopy(tournament) if tournament else None
	if data and _is_weekly(data["tournament_type_id"]):
		uid = uid or player["playerInfo"].get("pid")
		data["ranking"] = weekly_ranking(player, uid, data.get("week", week_of(ts)), ts)
	left = week_start(week_of(ts) + 1) - int(ts)
	return {
		"tournament": data,
		# (the weekly one shows the prize of the first place)
		"tournament_reward_id": {**{t: str(reward_index(t, ts)) for t in _general_types()},
			**{t: "0" for t in _weekly_types()}},
		# open all week, until Monday 00:00 UTC
		"tournament_weekly": {t: {"open": "1", "full": "0", "timeLeft": left} for t in _weekly_types()},
		"tournament_friends": [],
	}


def join(player, uid, type_id, team, formation, ts, rng=random):
	"""Joins a tournament of `type_id` with `team` (unit ids): the lords take the other places.

	Returns (result, refund): result "OK", "NOTEAM" or "NOK" (unknown tournament)."""
	definition = _definition(type_id)
	if not definition:
		return "NOK", True
	if not team:
		return "NOTEAM", True
	if get_tournament(player):
		return "OK", False
	info = player["playerInfo"]
	level = int(player["maps"][0].get("level", 1))
	formation = int(formation or 0) % NUM_FORMATIONS
	me = _player_entry(uid, info.get("name", "Player"), level, _by_strength(team), formation)
	players = [me]
	weekly = _is_weekly(type_id)
	# the weekly tournament: any three lords of the twelve, with teams as strong as the player's
	lords = _lords(level, rng, any_level=weekly)
	for (pid, name, lord_level), factor in zip(lords, WEEKLY_STRENGTHS if weekly else LORD_STRENGTHS):
		# a defender's formation is the mirror of the same formation (config/patch/4-tournament.json)
		lord_team = _by_strength(_lord_team(team, factor, rng))
		players.append(_player_entry(pid, name, lord_level, lord_team, NUM_FORMATIONS + rng.randrange(NUM_FORMATIONS)))
	for attacker in players:
		attacker["matches"] = [_match(attacker, victim) for victim in players if victim is not attacker]
	player["privateState"][STATE_KEY] = {
		"tournament_id": f"{uid}-{int(ts)}",
		"tournament_type_id": str(type_id),
		"name": definition.get("name", ""),
		"private": "0",
		"owner_id": str(uid),
		"owner": info.get("name", ""),
		"reward_id": str(reward_index(type_id, ts)),
		"point_type": 0,
		"date_created": int(ts),
		"date_ready": int(ts),
		"date_finished": None,
		"match_playing": False,
		"rewarded": False,
		"players": players,
		"week": week_of(ts),
	}
	log.info(f"Tournament: {info.get('name')} joined {definition.get('name')} against "
		+ ", ".join(p["user_name"] for p in players[1:]))
	return "OK", False


def start_match(player, uid, victim_id, ts):
	tournament = get_tournament(player)
	if not tournament:
		return False
	match = _find_match(tournament, uid, victim_id)
	if not match or match["finished"]:
		return False
	match["date_started"] = int(ts)
	tournament["match_playing"] = True
	return True


def finish_match(player, uid, victim_id, won, points, ts, rng=random):
	"""Records the player's match; the lords play theirs.

	Returns None, or when the tournament ends {"prize": prize of the winner or None, "honor": honor of the place}."""
	tournament = get_tournament(player)
	if not tournament:
		return None
	match = _find_match(tournament, uid, victim_id)
	if not match or match["finished"]:
		return None
	try:
		points = max(0.0, float(points))
	except (TypeError, ValueError):
		points = 0.0
	match.update({
		"finished": True,
		"attacker_won": bool(won),
		"attacker_points": round(points, 2),
		"date_started": int(match["date_started"] or ts),
		"date_finished": int(ts),
	})
	tournament["match_playing"] = False
	me = next(p for p in tournament["players"] if p["user_id"] == str(uid))
	done = all(m["finished"] for m in me["matches"])
	_play_lords(tournament, str(uid), ts, rng, all_matches=done)
	if not done or tournament["rewarded"]:
		return None
	tournament["date_finished"] = int(ts)
	tournament["rewarded"] = True
	place = ranking(tournament).index(str(uid))
	honors = honor_points(tournament["tournament_type_id"])
	weekly = _is_weekly(tournament["tournament_type_id"])
	if weekly:
		# the prize of the weekly tournament is the one of the place at the end of the week
		_record_weekly(player, tournament, me, ts)
	result = {"prize": prize(tournament) if place == 0 and not weekly else None,
		"honor": honors[place] if place < len(honors) else 0}
	log.info(f"Tournament: {me['user_name']} finished {place + 1} of {len(tournament['players'])} in {tournament['name']}")
	return result


def prize(tournament):
	definition = _definition(tournament["tournament_type_id"]) or {}
	prizes = definition.get("prize") or [{}]
	return prizes[int(tournament["reward_id"]) % len(prizes)]


def leave(player):
	"""Leaves the tournament. Returns whether the entry fee is refunded (before any match)."""
	tournament = get_tournament(player)
	player["privateState"][STATE_KEY] = None
	if not tournament or tournament.get("date_finished"):
		return False, None
	played = any(m["finished"] for p in tournament["players"] for m in p["matches"])
	return not played, tournament["tournament_type_id"]


def clean(player):
	player["privateState"][STATE_KEY] = None


# --- The weekly tournament ---------------------------------------------------------------------

def week_of(ts):
	"""Weeks since the epoch, from Monday 00:00 UTC (the epoch was a Thursday)."""
	return (int(ts) // DAY + 3) // 7


def week_start(week):
	return (int(week) * 7 - 3) * DAY


def _is_weekly(type_id):
	return bool(int((_definition(type_id) or {}).get("weekly_tournaments") or 0))


def _lord_week(pid, week, ts):
	"""(best score, time of that tournament, matches played) of a lord in `week`, as of `ts`.

	Each lord plays at most one tournament a day; their scores are drawn from the week and the lord,
	so that the ranking stays the same from one visit to the next."""
	rng = random.Random(f"weekly:{week}:{pid}")
	final = WEEKLY_MAX_SCORE * rng.uniform(*WEEKLY_LORD_SCORES)
	best_day = rng.randrange(7)
	days = []
	for day in range(7):
		if day == best_day:
			days.append((final, rng.randint(420, 1500)))
		elif rng.random() < 0.7:
			days.append((final * rng.uniform(0.5, 0.97), rng.randint(420, 1500)))
		else:
			days.append(None)
	today = 7 if ts >= week_start(week + 1) else max(0, (int(ts) - week_start(week)) // DAY) + 1
	played = [d for d in days[:today] if d]
	if not played:
		return 0.0, 0, 0
	best = max(played, key=lambda d: (d[0], -d[1]))
	return float(round(best[0])), best[1], 3 * len(played)


def _weekly_state(player, week):
	state = player["privateState"].get(WEEKLY_KEY)
	if not state or state.get("week") != week:
		return {"week": week, "best": 0.0, "time": 0, "matches": 0, "rewarded": False}
	return state


def weekly_ranking(player, uid, week, ts):
	"""{"top": the first ten rows, "user": the player's row, "total_user": n}, as TournamentResultTabResults reads it."""
	try:
		rivals = load_json_rivals()
	except (OSError, ValueError, KeyError):
		rivals = []
	state = _weekly_state(player, week)
	best, time, matches = float(state["best"]), int(state["time"]), int(state["matches"])
	# the tournament being played counts as it goes
	current = get_tournament(player)
	if current and _is_weekly(current["tournament_type_id"]) and current.get("week") == week:
		me = next((p for p in current["players"] if p["user_id"] == str(uid)), None)
		# (once it has ended, it is in the player's week already)
		if me and not current.get("date_finished"):
			matches += sum(1 for m in me["matches"] if m["finished"])
			if _score(me) > best:
				best, time = _score(me), _time(me)
	rows = [{"user_id": str(uid), "user_name": player["playerInfo"].get("name", "Player"),
		"score": best, "time": time, "played": matches, "honor": int(player["playerInfo"].get("honor_points", 0))}]
	for r in rivals:
		points, lord_time, lord_matches = _lord_week(r["pid"], week, ts)
		rows.append({"user_id": str(r["pid"]), "user_name": r["name"],
			"score": points, "time": lord_time, "played": lord_matches, "honor": _lord_honor(r)})
	rows.sort(key=lambda r: (-r["score"], r["time"], r["user_id"] != str(uid)))
	# the client shows "matches" under Score and "points" under Honor points
	shown = [{"user_id": r["user_id"], "user_name": r["user_name"], "rank": n + 1, "time": r["time"],
		"matches": int(r["score"]), "points": r["honor"], "played": r["played"]} for n, r in enumerate(rows)]
	user = next(r for r in shown if r["user_id"] == str(uid))
	# a list: the client gives the prizes in its order (and numbers it, tools/patch_client_tournament.py)
	return {"top": shown[:WEEKLY_WINNERS], "user": user, "total_user": len(shown)}


def _lord_honor(rival):
	"""The honor of a lord: their level and their past tournaments."""
	return int(rival["level"]) * 60 + random.Random(f"honor:{rival['pid']}").randint(0, 400)


def weekly_prize(type_id, rank):
	"""The prize of a place of the weekly ranking (1 for the first), None past the winners."""
	prizes = (_definition(type_id) or {}).get("prize") or []
	if 1 <= rank <= min(WEEKLY_WINNERS, len(prizes)):
		return prizes[rank - 1]
	return None


def give_prize(player, prize):
	"""Gold or cash, and units to the storage of the home village."""
	home = player["maps"][0]
	for resource, amount in (prize or {}).items():
		if resource == "u":
			for unit, quantity in (amount or {}).items():
				add_store_item(home, unit, int(quantity))
		elif resource in ("g", "c", "w", "s", "f"):
			give_resource_type(player, home, resource, int(amount))


def settle_weekly(player, uid, ts):
	"""Gives the prize of the last week the player played, once it is over. Returns (rank, prize) or None."""
	state = player["privateState"].get(WEEKLY_KEY)
	if not state or state.get("rewarded") or week_of(ts) <= int(state.get("week", 0)):
		return None
	week = int(state["week"])
	state["rewarded"] = True
	if not state.get("matches"):
		return None
	types = _weekly_types()
	rank = weekly_ranking(player, uid, week, week_start(week + 1))["user"]["rank"]
	prize = weekly_prize(types[0], rank) if types else None
	if prize:
		give_prize(player, prize)
	log.info(f"Weekly tournament: {player['playerInfo'].get('name')} ended week {week} at place {rank}, prize {prize}")
	return rank, prize


def _record_weekly(player, tournament, me, ts):
	"""A weekly tournament ended: its score is the player's best of the week when it beats it."""
	week = tournament.get("week", week_of(ts))
	if week != week_of(ts):
		return
	state = _weekly_state(player, week)
	state["matches"] = int(state["matches"]) + len(me["matches"])
	score, time = _score(me), _time(me)
	if score > float(state["best"]) or (score == float(state["best"]) and time < int(state["time"])):
		state["best"], state["time"] = score, time
	player["privateState"][WEEKLY_KEY] = state
