"""New adventure islands in the map of the quests, described by the game config.

The map of the quests (PopupQuestsManager) shows one button per island of
globals.ISLE_ORDER, at the place of buttonCoords (hard-coded, one per island) and with the name
of the island item of questIdConversor (quest id -> island item, hard-coded). Clicking an
island (goToIsland) finds its quest id again from the island item (a hard-coded switch), and
Quest.setIslandQuest makes the quest object of the id (one class per quest).

This tool lets the server add islands with globals.SE_ISLES:

    {"list":     [[quest id, island item id, x, y], ...],   (one per island added to ISLE_ORDER)
     "island":   {island item id: quest id},
     "requires": {quest id: quest id that must be won first},
     "quest":    {quest id: [hardcore quest class 1-7, literal id of the loading text, island item id,
                             ground (optional: a Constants.ID_LAND_* name, e.g. "ID_LAND_HIELO")]},
     "ids":      [quest id, ...]}

1. PopupQuestsManager.<init> adds the islands of "list" to questIdConversor and buttonCoords.
2. PopupQuestsManager.goToIsland finds the quest id of an island of "island" (the switch has
   none), and shows "quest locked" while the quest of "requires" is not won.
3. Quest.setIslandQuest makes, for a quest of "quest", the quest of one of the hardcore
   islands (QuestIslaHardN: every enemy must be killed; N gives the ground of the map), with
   the id of the new quest (sent to the server at the end) and its own loading text.
4. QuestIslaHardGeneric.hardcoreQuests (the loading popup shows the text of the quest for
   these ids) gets the ids of "ids".
5. getTerrainTileId of the hardcore islands (QuestIslaHardGeneric and QuestIslaHard1-6) gives
   the ground of "quest" when it has one: the ice of the frozen islands is a ground no
   hardcore island has.

Without SE_ISLES in the config, the client behaves as before.

Six strings are added at the end of the string pool of the ABC block; the method bodies are
never shifted (see patch_client_lands.py): new code is appended at the end of a method.

Usage: python tools/patch_client_isles.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_isles.py --check <file.swf>
"""
import re
import struct
import sys
import zlib

from patch_client_battle import U30
from patch_client_lands import (Abc, Reader, abc_offset, detour, patch_swf, read_swf, s24_bytes,
	tags, u30_bytes)

KEY = "SE_ISLES"
NEW_STRINGS = [KEY, "list", "island", "requires", "quest", "ids"]


# ---------------------------------------------------------------- constant pool

def _pool(abc):
	"""Positions of the string pool and the kinds of the multinames."""
	r = Reader(abc, 4)
	for _ in range(2):
		for _ in range(max(0, r.u30() - 1)):
			r.u30()
	r.skip(8 * max(0, r.u30() - 1))
	str_count_pos = r.pos
	count = r.u30()
	strings = [None]
	for _ in range(max(0, count - 1)):
		n = r.u30()
		strings.append(abc[r.pos:r.pos + n].decode("utf-8", "replace"))
		r.skip(n)
	str_end = r.pos
	nss = [None]
	for _ in range(max(0, r.u30() - 1)):
		kind = r.u8()
		nss.append((kind, strings[r.u30()]))
	nssets = [None]
	for _ in range(max(0, r.u30() - 1)):
		nssets.append([r.u30() for _ in range(r.u30())])
	late = []  # MultinameL with the public namespace (runtime names: obj[name])
	for i in range(1, r.u30()):
		kind = r.u8()
		if kind in (0x07, 0x0D, 0x09, 0x0E):
			r.u30(); r.u30()
		elif kind in (0x0F, 0x10):
			r.u30()
		elif kind in (0x1B, 0x1C):
			nsset = r.u30()
			if kind == 0x1B and any(nss[n] == (0x16, "") for n in nssets[nsset]):
				late.append(i)
		elif kind == 0x1D:
			r.u30()
			for _ in range(r.u30()):
				r.u30()
	return str_count_pos, count, str_end, strings, late


def add_strings(abc, texts):
	"""(abc, {text: encoded index}): the texts missing from the string pool are added at its end."""
	str_count_pos, count, str_end, strings, _ = _pool(abc)
	old_count = count
	index = {s: i for i, s in reversed(list(enumerate(strings))) if s is not None}
	extra = bytearray()
	for text in texts:
		if text not in index:
			data = text.encode("utf-8")
			extra += u30_bytes(len(data)) + data
			index[text] = count
			count += 1
	old_count_len = len(u30_bytes(old_count))
	abc = abc[:str_count_pos] + u30_bytes(count) + abc[str_count_pos + old_count_len:str_end] + bytes(extra) + abc[str_end:]
	return abc, {t: u30_bytes(index[t]) for t in texts}


# ---------------------------------------------------------------- code

def assemble(parts):
	"""Code of parts: bytes, ("label", name), ("here", name) (emits a label instruction),
	(branch opcode, name) and ("switch", default, [cases])."""
	def size(part):
		if isinstance(part, tuple):
			if part[0] == "label":
				return 0
			if part[0] == "here":
				return 1
			if part[0] == "switch":
				return 1 + 3 + len(u30_bytes(len(part[2]) - 1)) + 3 * len(part[2])
			return 4
		return len(part)
	labels, pos = {}, 0
	for part in parts:
		if isinstance(part, tuple) and part[0] in ("label", "here"):
			labels[part[1]] = pos
		pos += size(part)
	out = bytearray()
	for part in parts:
		if isinstance(part, tuple):
			if part[0] == "label":
				continue
			if part[0] == "here":
				out += b"\x09"
			elif part[0] == "switch":
				base = len(out)
				out += b"\x1b" + s24_bytes(labels[part[1]] - base) + u30_bytes(len(part[2]) - 1)
				for case in part[2]:
					out += s24_bytes(labels[case] - base)
			else:
				out += bytes([part[0]]) + s24_bytes(labels[part[1]] - (len(out) + 4))
		else:
			out += part
	return bytes(out)


def _rewrite(abc_bytes, changes):
	"""changes: {body start: (new code, max_stack or None, local_count or None)}."""
	out, last = bytearray(), 0
	for start, end, method, max_stack, local_count, init_scope, max_scope, code_start, code_len in Abc(abc_bytes).bodies:
		if start not in changes:
			continue
		code, stack, locals_ = changes[start]
		out += abc_bytes[last:start]
		out += u30_bytes(method) + u30_bytes(max(max_stack, stack or 0)) + u30_bytes(max(local_count, locals_ or 0))
		out += u30_bytes(init_scope) + u30_bytes(max_scope) + u30_bytes(len(code)) + code
		out += abc_bytes[code_start + code_len:end]
		last = end
	return bytes(out + abc_bytes[last:])


def _one(abc, abc_bytes, name, fmt, where=None):
	"""The encoded multiname `name` for which fmt % mn is found (in `where`, else the block)."""
	where = abc_bytes if where is None else where
	found = [m for m in abc.mn(name) if fmt.replace(b"%", m) in where]
	if not found:
		raise ValueError(f"multiname {name} not found")
	return found[0]


def _bodies(abc_bytes, abc, pattern):
	found = []
	for body in abc.bodies:
		code = abc_bytes[body[7]:body[7] + body[8]]
		m = re.search(pattern, code, re.DOTALL)
		if m:
			found.append((body, code, m))
	return found


def class_methods(abc):
	"""{(class name, trait name): method index} of the instance traits of the classes."""
	r = Reader(abc, 4)
	for _ in range(2):
		for _ in range(max(0, r.u30() - 1)):
			r.u30()
	r.skip(8 * max(0, r.u30() - 1))
	strings = [""]
	for _ in range(max(0, r.u30() - 1)):
		n = r.u30()
		strings.append(abc[r.pos:r.pos + n].decode("utf-8", "replace"))
		r.skip(n)
	for _ in range(max(0, r.u30() - 1)):
		r.u8(); r.u30()
	for _ in range(max(0, r.u30() - 1)):
		for _ in range(r.u30()):
			r.u30()
	names = [None]
	for _ in range(max(0, r.u30() - 1)):
		kind = r.u8()
		name = None
		if kind in (0x07, 0x0D):
			r.u30(); name = strings[r.u30()]
		elif kind in (0x09, 0x0E):
			name = strings[r.u30()]; r.u30()
		elif kind in (0x0F, 0x10):
			name = strings[r.u30()]
		elif kind in (0x1B, 0x1C):
			r.u30()
		elif kind == 0x1D:
			r.u30()
			for _ in range(r.u30()):
				r.u30()
		names.append(name)
	for _ in range(r.u30()):
		params = r.u30()
		r.u30()
		for _ in range(params):
			r.u30()
		r.u30()
		flags = r.u8()
		if flags & 0x08:
			for _ in range(r.u30()):
				r.u30(); r.u8()
		if flags & 0x80:
			for _ in range(params):
				r.u30()
	for _ in range(r.u30()):
		r.u30()
		for _ in range(r.u30()):
			r.u30(); r.u30()
	out = {}
	for _ in range(r.u30()):
		cname = names[r.u30()]
		r.u30()
		if r.u8() & 0x08:
			r.u30()
		for _ in range(r.u30()):
			r.u30()
		r.u30()
		for _ in range(r.u30()):
			tname = names[r.u30()]
			kind = r.u8()
			k = kind & 0x0F
			if k in (0, 6):
				r.u30(); r.u30()
				if r.u30():
					r.u8()
			else:
				r.u30()
				method = r.u30()
				if k in (1, 2, 3):
					out[(cname, tname)] = method
			if kind & 0x40:
				for _ in range(r.u30()):
					r.u30()
	return out


TERRAIN_CLASSES = ["QuestIslaHardGeneric"] + [f"QuestIslaHard{k}" for k in range(1, 7)]


def regions(abc_bytes, abc):
	"""The places to patch: {name: (body, code, match)} (terrain: [bodies]), empty when already patched."""
	out = {}
	qic = b"(?:" + b"|".join(re.escape(m) for m in abc.mn("questIdConversor")) + b")"
	# newobject 29; initproperty questIdConversor; getlocal0; constructsuper 0; getlocal0; getlocal1; initproperty x
	found = _bodies(abc_bytes, abc, rb"\x55\x1d\x68" + qic + rb"\xd0\x49\x00\xd0\xd1\x68" + U30)
	if len(found) == 1:
		out["init"] = found[0]
	# goToIsland: pushfalse; setlocal3; getlex Base; getproperty Items; getproperty globals; getproperty QUESTS_MIN_LEVELS
	mins = b"(?:" + b"|".join(re.escape(m) for m in abc.mn("QUESTS_MIN_LEVELS")) + b")"
	found = _bodies(abc_bytes, abc, rb"\x27\xd7(\x60" + U30 + rb"\x66" + U30 + rb"\x66" + U30 + rb")\x66" + mins + rb"\xd2")
	found = [f for f in found if any(b"\x66" + m in f[1] for m in abc.mn("ID_BUILDING_ISLE_GOD_3"))]
	if len(found) == 1:
		out["click"] = found[0]
	# setIslandQuest: findproperty currentQuest; pushnull; setproperty currentQuest; findproperty bFinalTreasureCollected
	cq = b"(?:" + b"|".join(re.escape(m) for m in abc.mn("currentQuest")) + b")"
	bf = b"(?:" + b"|".join(re.escape(m) for m in abc.mn("bFinalTreasureCollected")) + b")"
	found = _bodies(abc_bytes, abc, rb"\x5e" + cq + rb"\x20\x61" + cq + rb"\x5e" + bf + rb"\x27")
	if len(found) == 1:
		out["quest"] = found[0]
	# hardcoreQuests: ...; getlex Constants; getproperty QUEST_HARDCORE_6; getlex Constants; getproperty QUEST_HARDCORE_7; newarray 7; returnvalue
	h6 = b"(?:" + b"|".join(re.escape(m) for m in abc.mn("QUEST_HARDCORE_6")) + b")"
	h7 = b"(?:" + b"|".join(re.escape(m) for m in abc.mn("QUEST_HARDCORE_7")) + b")"
	found = _bodies(abc_bytes, abc, rb"\x60" + U30 + rb"\x66" + h6 + rb"\x60" + U30 + rb"\x66" + h7 + rb"\x56\x07\x48\Z")
	if len(found) == 1:
		out["hard"] = found[0]
	# getTerrainTileId of the hardcore islands: getlocal0; pushscope; getlex Constants; getproperty ID_LAND_*; returnvalue
	methods = class_methods(abc_bytes)
	wanted = {methods.get((c, "getTerrainTileId")) for c in TERRAIN_CLASSES} - {None}
	terrain = [b for b in abc.bodies if b[2] in wanted
		and re.fullmatch(rb"\xd0\x30\x60" + U30 + rb"\x66" + U30 + rb"\x48", abc_bytes[b[7]:b[7] + b[8]])]
	if len(terrain) == len(TERRAIN_CLASSES):
		out["terrain"] = terrain
	return out


def patch_abc(abc_bytes):
	report = {"init": 0, "click": 0, "quest": 0, "hard": 0, "terrain": 0}
	abc = Abc(abc_bytes)
	if len(regions(abc_bytes, abc)) != 5:
		return abc_bytes, report
	abc_bytes, S = add_strings(abc_bytes, NEW_STRINGS)
	abc = Abc(abc_bytes)
	found = regions(abc_bytes, abc)
	late_ids = _pool(abc_bytes)[4]
	changes = {}

	def late_in(code):
		for i in late_ids:
			if b"\x66" + u30_bytes(i) in code:
				return u30_bytes(i)
		return u30_bytes(late_ids[0])

	def ps(text):
		return b"\x2c" + S[text]

	# getlex Base; getproperty Items; getproperty globals (from goToIsland)
	body, code, m = found["click"]
	GLOBALS = m.group(1)

	# 1. PopupQuestsManager.<init>
	body, code, m = found["init"]
	L = late_in(code)
	region = m.group(0)
	qic = region[3:region.index(b"\xd0\x49\x00")]
	bc = _one(abc, abc_bytes, "buttonCoords", b"\x68%", code)
	push = _one(abc, abc_bytes, "push", b"\x4f%\x01", code)
	length = _one(abc, abc_bytes, "length", b"\x66%", code)
	entry = lambda k: b"\x62\x0f\x62\x0a\x66" + L + b"\x24" + bytes([k]) + b"\x66" + L
	new_code = assemble([
		region,
		GLOBALS + ps(KEY) + b"\x66" + L + b"\x2a", (0x12, "skip"),
		ps("list") + b"\x66" + L + b"\x63\x0f" + b"\x24\x00\x63\x0a", (0x10, "check"),
		("here", "loop"),
		b"\xd0\x66" + qic + entry(0) + entry(1) + b"\x61" + L,
		b"\xd0\x66" + bc + entry(2) + entry(3) + b"\x56\x02\x4f" + push + b"\x01",
		b"\xc2\x0a",
		("label", "check"),
		b"\x62\x0a\x62\x0f\x66" + length, (0x15, "loop"),
		(0x10, "end"),
		("label", "skip"), b"\x29",
		("label", "end"),
	])
	c = bytearray(code)
	appended = bytearray()
	# never taken: drops `this` and the object
	detour(c, appended, m.start(), m.end(), new_code, dead_path=b"\x55\x1d\x29\x29")
	# the region starts with `this` and the 29 pairs of the object on the stack: pushtrue adds one
	changes[body[0]] = (bytes(c + appended), body[3] + 1, 16)
	report["init"] = 1

	# 2. PopupQuestsManager.goToIsland
	body, code, m = found["click"]
	L = late_in(code)
	region = code[m.start():m.end(1)]  # pushfalse ... getproperty globals (leaves globals)
	# getlocal1; getproperty buildingReference; getproperty building; getproperty id
	bid = re.search(rb"\xd1\x66(" + U30 + rb")\x66(" + U30 + rb")\x66(" + U30 + rb")", code)
	refs = [abc.names[Reader(g, 0).u30()] for g in bid.groups()] if bid else None
	if refs != ["buildingReference", "building", "id"]:
		raise ValueError("goToIsland: building id not found")
	building_id = bid.group(0)
	ranks = None
	for b_ in abc.mn("Base"):
		for p in abc.mn("Player"):
			for q in abc.mn("questsRank"):
				if b"\x60" + b_ + b"\x66" + p + b"\x66" + q in abc_bytes:
					ranks = b"\x60" + b_ + b"\x66" + p + b"\x66" + q
	alert = re.search(rb"\x60" + U30 + rb"\x66" + U30 + rb"(\x60" + U30 + rb")\1\x66" + U30 + rb"\x46" + U30 + rb"\x01\x4f" + U30 + rb"\x01", code)
	if not ranks or not alert or not any(b"\x66" + m_ in alert.group(0) for m_ in abc.mn("AVISO_QUEST_BLOQUEADA")):
		raise ValueError("goToIsland: questsRank or the alert not found")
	new_code = assemble([
		b"\xd2\x20", (0x14, "done"),  # quest id already known
		GLOBALS + ps(KEY) + b"\x66" + L + b"\x2a", (0x12, "none"),
		ps("island") + b"\x66" + L + building_id + b"\x66" + L + b"\x85\xd6",
		GLOBALS + ps(KEY) + b"\x66" + L + ps("requires") + b"\x66" + L + b"\xd2\x66" + L + b"\x2a", (0x12, "free"),
		ranks + b"\x2b\x66" + L, (0x11, "done"),
		alert.group(0) + b"\x47",
		("label", "free"), b"\x29", (0x10, "done"),
		("label", "none"), b"\x29",
		("label", "done"),
		region,
	])
	c = bytearray(code)
	appended = bytearray()
	detour(c, appended, m.start(), m.end(1), new_code, dead_path=b"\x20")  # never taken: leaves one value
	changes[body[0]] = (bytes(c + appended), 10, None)
	report["click"] = 1

	# 3. Quest.setIslandQuest
	body, code, m = found["quest"]
	L = late_in(code)
	cq = re.match(U30, code[m.start() + 1:]).group(0)
	region_end = m.start() + 1 + len(cq) + 1 + 1 + len(cq)
	sqn = _one(abc, abc_bytes, "sQuestName", b"\x5e%", code)
	drag = _one(abc, abc_bytes, "dragEnabled", b"\x5e%", code)
	item = re.search(rb"\x60" + U30 + rb"\x66" + U30 + rb"\x60" + U30 + rb"\x66" + U30 + rb"\x46(" + U30 + rb")\x01", code)
	api = re.search(rb"(\x60" + U30 + rb"\x66" + U30 + rb")\x60", item.group(0)).group(1) if item else None
	if not item or abc.names[Reader(item.group(1), 0).u30()] != "getItem":
		raise ValueError("setIslandQuest: getItem not found")
	get_item = item.group(1)
	name = _one(abc, abc_bytes, "name", b"\x66%", code)
	hard = []
	for k in range(1, 8):
		hard.append(_one(abc, abc_bytes, f"QuestIslaHard{k}", b"\x5d%\x4a%\x00", code))
	lit = re.search(rb"(\x60" + U30 + rb")\1\x66" + U30 + rb"\x46(" + U30 + rb")\x01", code)
	if not lit or abc.names[Reader(lit.group(2), 0).u30()] != "getLiteral":
		raise ValueError("setIslandQuest: getLiteral not found")
	language, get_literal = lit.group(1), lit.group(2)
	qid = _one(abc, abc_bytes, "_questId", b"\x5e%", abc_bytes)
	# Base.Main.idsUsersQuest: the ids of the quest maps (Base.loadMap enters the quest mode for them)
	ids_quest = None
	for b_ in abc.mn("Base"):
		for m_ in abc.mn("Main"):
			for q in abc.mn("idsUsersQuest"):
				if b"\x60" + b_ + b"\x66" + m_ + b"\x66" + q in abc_bytes:
					ids_quest = b"\x60" + b_ + b"\x66" + m_ + b"\x66" + q
	if ids_quest is None:
		raise ValueError("Base.Main.idsUsersQuest not found")
	# questDescrip of QuestIslaHardGeneric: set by QuestIslaHard1.<init>
	hc1 = abc.string("QUEST_HARDCORE_1")
	descrip = None
	for start, end, *_rest, code_start, code_len in abc.bodies:
		c_ = abc_bytes[code_start:code_start + code_len]
		if any(b"\x2c" + h in c_ for h in hc1):
			for m_ in abc.mn("questDescrip"):
				if b"\x68" + m_ in c_:
					descrip = m_
	if descrip is None:
		raise ValueError("questDescrip not found")
	parts = [
		GLOBALS + ps(KEY) + b"\x66" + L + b"\x2a", (0x12, "nope"),
		ps("quest") + b"\x66" + L + b"\xd1\x66" + L + b"\x2a", (0x12, "nope"),
		b"\xd7",  # setlocal3: [class, text, island]
		b"\x5e" + sqn + api + b"\xd3\x24\x02\x66" + L + b"\x46" + get_item + b"\x01\x66" + name + b"\x85\x61" + sqn,
		b"\xd3\x24\x00\x66" + L + b"\x73\xc1",
		("switch", "h1", [f"h{k}" for k in range(1, 8)]),
	]
	for k in range(1, 8):
		parts += [("label", f"h{k}"), b"\x5d" + hard[k - 1] + b"\x4a" + hard[k - 1] + b"\x00", (0x10, "built")]
	parts += [
		("label", "built"),
		ids_quest + b"\xd1\x4f" + push + b"\x01",
		b"\x2a\xd1\x61" + qid,
		b"\x2a" + language + b"\xd3\x24\x01\x66" + L + b"\x73\x46" + get_literal + b"\x01\x61" + descrip,
		b"\x5e" + cq + b"\x2b\x61" + cq,
		b"\x5e" + drag + b"\x26\x61" + drag,
		(0x10, "end"),
		("label", "nope"), b"\x29\x5e" + cq + b"\x20\x61" + cq,
		("label", "end"),
	]
	c = bytearray(code)
	appended = bytearray()
	detour(c, appended, m.start(), region_end, assemble(parts))
	changes[body[0]] = (bytes(c + appended), 8, 4)
	report["quest"] = 1

	# 4. QuestIslaHardGeneric.hardcoreQuests: the array, concat the ids of SE_ISLES
	# (the end of the getter: the new code replaces it, nothing jumps there)
	body, code, m = found["hard"]
	concat = _one(abc, abc_bytes, "concat", b"\x46%\x01")
	new_code = assemble([
		m.group(0)[:-1],  # ... newarray 7
		GLOBALS + ps(KEY) + b"\x66" + L + b"\x2a", (0x12, "none"),
		ps("ids") + b"\x66" + L + b"\x46" + concat + b"\x01\x48",
		("label", "none"), b"\x29\x48",
	])
	changes[body[0]] = (code[:m.start()] + new_code, body[3] + 3, None)
	report["hard"] = 1

	# 5. getTerrainTileId: the ground of SE_ISLES.quest[this._questId][3], else the island's own
	# (QuestBase has _questId: every quest has it)
	L = u30_bytes(late_ids[0])
	for body in found["terrain"]:
		code = abc_bytes[body[7]:body[7] + body[8]]
		new_code = assemble([
			b"\xd0\x30",
			GLOBALS + ps(KEY) + b"\x66" + L + b"\x2a", (0x12, "none"),
			ps("quest") + b"\x66" + L + b"\xd0\x66" + qid + b"\x66" + L + b"\x2a", (0x12, "none"),
			b"\x24\x03\x66" + L + b"\x2a", (0x12, "none"),
			code[2:re.match(rb"\xd0\x30\x60" + U30, code).end()] + b"\x2b\x66" + L + b"\x48",  # Constants[name]
			("label", "none"), b"\x29",
			code[2:],
		])
		changes[body[0]] = (new_code, 4, None)
		report["terrain"] += 1
	if report["terrain"] != len(TERRAIN_CLASSES):
		raise ValueError("getTerrainTileId: not every hardcore island found")
	report["terrain"] = 1

	return _rewrite(abc_bytes, changes), report


def state(body):
	"""'patched', 'original' or None (no map of the quests) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if b"PopupQuestsManager" not in abc_bytes:
				return None
			found = regions(abc_bytes, Abc(abc_bytes))
			if len(found) == 5 and KEY.encode() not in abc_bytes:
				return "original"
			return "patched" if KEY.encode() in abc_bytes else None
	return None


def main(argv):
	if len(argv) >= 2 and argv[0] == "--check":
		result = state(read_swf(argv[1])[1])
		print(f"{argv[1]}: {'patched' if result == 'patched' else 'NOT patched'}")
		return 0 if result == "patched" else 1
	if not argv:
		print(__doc__)
		return 2
	src = argv[0]
	dst = argv[1] if len(argv) > 1 else src
	version, body = read_swf(src)
	result = state(body)
	if result == "patched":
		print(f"{src}: already patched")
		return 0
	if result is None:
		print(f"{src}: no map of the quests to patch, not written")
		return 1
	new_body, report = patch_swf(body, patch_abc)
	if sum(report.values()) != 5 or state(new_body) != "patched":
		print(f"{src}: not written: {report}")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: islands of the config in the map of the quests {report}")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
