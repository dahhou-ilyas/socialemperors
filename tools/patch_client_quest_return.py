"""The map of the quests opens on the page of the island played last, when it is further.

The map of the quests (PopupQuestsManager) opens on the page of the next quest to play: its
constructor scrolls to the button of Player.unlockedQuestIndex (an index in ISLE_ORDER, the
order of the buttons). The quests of the sagas (config/content/saga_*.json) are at the end of
that order, on the last pages, and they do not move unlockedQuestIndex: after a quest of a saga,
the map opened again on the page of the campaign (page 1 for a new player), not on the page of
the saga.

- onIslandClick (an island is chosen) now begins with

      Base.Main.settings.data["SE_LAST_ISLE"] = NewQuestIslandButton(event.currentTarget).ref;

  (ref: the index of the button; settings: the SharedObject of the settings of the game, music
  and sound, kept by the player. The config, Base.Items.globals, is loaded again when the
  player comes back from a quest: a value written in it is lost).

- The constructor, before it computes the page to show (currentScroll from the x of
  arrBtns[unlockedQuestIndex]), runs

      var last = Base.Main.settings.data["SE_LAST_ISLE"];
      if (last != undefined && int(last) > index) index = int(last);

  index being the local variable that holds unlockedQuestIndex there (the lock and the arrow
  of the islands are computed before, with the real value). After a quest of the campaign, the
  next quest is further than the island played: the map opens on it as before.

The second change is a detour (patch_client_lands.detour) of the statement before that
computation (txtCompletedStars.text = ..., the stack is empty before and after it): the code
`getlocal0; getlex Math; getlocal0; getproperty arrBtns; getlocal <index>; getproperty [];
pushnull; ifeq` (arrBtns[index] != null) follows it in the constructor.

Usage: python tools/patch_client_quest_return.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_quest_return.py --check <file.swf>
"""
import re
import struct
import sys
import zlib

from patch_client_battle import U30
from patch_client_isles import _pool, _rewrite, add_strings, assemble, class_methods
from patch_client_lands import Abc, Reader, abc_offset, detour, patch_swf, read_swf, tags, u30_bytes

CLASS, CLICK = "PopupQuestsManager", "onIslandClick"
KEY = "SE_LAST_ISLE"


def _click(abc_bytes, abc):
	"""(body, code, getlocal1...ref) of onIslandClick."""
	method = class_methods(abc_bytes).get((CLASS, CLICK))
	body = next((b for b in abc.bodies if b[2] == method), None)
	if body is None:
		raise ValueError(f"{CLASS}.{CLICK} not found")
	code = abc_bytes[body[7]:body[7] + body[8]]
	if not code.startswith(b"\xd0\x30") or not code.endswith(b"\x47"):
		raise ValueError(f"{CLASS}.{CLICK}: unexpected code")

	def one(pattern, names):
		for m in re.finditer(pattern, code):
			if [abc.names[Reader(g, 0).u30()] for g in m.groups()] == names:
				return m.group(0)
		raise ValueError(f"{CLASS}.{CLICK}: {names} not found")

	# getlocal1; getproperty currentTarget; getlex NewQuestIslandButton; astypelate (junk jump) getproperty ref
	target = one(rb"\xd1\x66(" + U30 + rb")\x60(" + U30 + rb")\x87", ["currentTarget", "NewQuestIslandButton"])
	ref = [m for m in abc.mn("ref") if b"\x66" + m in code]
	if len(ref) != 1:
		raise ValueError(f"{CLASS}.{CLICK}: ref not found")
	return body, code, target + b"\x66" + ref[0]


def _store(abc_bytes, abc):
	"""getlex Base; getproperty Main; getproperty settings; getproperty data (the SharedObject of
	the settings of the game), as the game writes it."""
	pattern = rb"\x60(" + U30 + rb")\x66(" + U30 + rb")\x66(" + U30 + rb")\x66(" + U30 + rb")"
	for m in re.finditer(pattern, abc_bytes):
		if [abc.names[Reader(g, 0).u30()] for g in m.groups()] == ["Base", "Main", "settings", "data"]:
			return m.group(0)
	raise ValueError("Base.Main.settings.data not found")


def _scroll(abc_bytes, abc, key=None):
	"""(body, code, start, resume, index) of the constructor. The scroll to the next quest:
	getlocal0; getlex Math; getlocal0; getproperty arrBtns; getlocal <index>; getproperty [];
	pushnull; ifeq. start, resume: the statement before it, txtCompletedStars.text = ...,
	where the stack is empty (or the detour that replaced it, in a method that pushes the
	string `key`: start is None then). index: the local variable (bytes)."""
	pattern = (rb"\xd0\x60(?P<math>" + U30 + rb")\xd0\x66(?P<btns>" + U30 + rb")\x62(?P<index>" + U30
		+ rb")\x66" + U30 + rb"\x20\x13")
	stars = abc.mn("txtCompletedStars")
	found = []
	for body in abc.bodies:
		code = abc_bytes[body[7]:body[7] + body[8]]
		for m in re.finditer(pattern, code):
			if [abc.names[Reader(m.group(g), 0).u30()] for g in ("math", "btns")] != ["Math", "arrBtns"]:
				continue
			p = m.start()
			if key is not None and key in code and re.search(rb"\x26\x11...\x02*\x09\Z", code[max(0, p - 64):p], re.S):
				found.append((body, code, None, p, m.group("index")))
				continue
			starts = [code.rfind(b"\x60" + s, max(0, p - 48), p) for s in stars]
			start = max(starts, default=-1)
			if start >= 0 and re.search(rb"\x61" + U30 + rb"\Z", code[start:p]):
				found.append((body, code, start, p, m.group("index")))
	if len(found) != 1:
		raise ValueError(f"{CLASS}: the scroll to the next quest not found")
	return found[0]


def _patched(abc_bytes, abc):
	"""(click done, scroll done)."""
	strings = _pool(abc_bytes)[3]
	if KEY not in strings:
		return False, False
	key = b"\x2c" + u30_bytes(strings.index(KEY))
	body, code, _ = _click(abc_bytes, abc)
	click = key in code[:64]
	scroll = _scroll(abc_bytes, abc, key + b"\x66")[2] is None
	return click, scroll


def patch_abc(abc_bytes):
	report = {}
	if CLASS.encode() not in abc_bytes:
		return abc_bytes, report
	abc = Abc(abc_bytes)
	if all(_patched(abc_bytes, abc)):
		return abc_bytes, report
	abc_bytes, S = add_strings(abc_bytes, [KEY])
	abc = Abc(abc_bytes)
	click_done, scroll_done = _patched(abc_bytes, abc)
	L = u30_bytes(_pool(abc_bytes)[4][0])  # obj[name] (public namespace)
	key = b"\x2c" + S[KEY]
	body, code, ref = _click(abc_bytes, abc)
	store = _store(abc_bytes, abc)
	changes = {}
	if not click_done:
		# Base.Main.settings.data[KEY] = NewQuestIslandButton(event.currentTarget).ref
		changes[body[0]] = (b"\xd0\x30" + store + key + ref + b"\x61" + L + code[2:], 4, None)
		report["click"] = 1
	if not scroll_done:
		body, code, start, resume, index = _scroll(abc_bytes, abc)
		new_code = assemble([
			store + key + b"\x66" + L,  # data[KEY]
			b"\x2a\x21\xab", (0x11, "none"),  # dup; pushundefined; equals; iftrue
			b"\x73\x2a\x62" + index + b"\xaf", (0x12, "none"),  # convert_i; dup; getlocal; greaterthan; iffalse
			b"\x63" + index, (0x10, "go"),  # setlocal
			("label", "none"), b"\x29",  # pop
			("label", "go"),
			code[start:resume],  # txtCompletedStars.text = ...
		])
		c = bytearray(code)
		appended = bytearray()
		detour(c, appended, start, resume, new_code)
		changes[body[0]] = (bytes(c + appended), 4, None)
		report["scroll"] = 1
	return _rewrite(abc_bytes, changes), report


def state(body):
	"""'patched', 'original' or None (no map of the quests) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if CLASS.encode() not in abc_bytes:
				continue
			try:
				return "patched" if all(_patched(abc_bytes, Abc(abc_bytes))) else "original"
			except ValueError:
				return None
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
	if state(new_body) != "patched":
		print(f"{src}: not written: {report}")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: the map of the quests opens on the island played last ({', '.join(report)})")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
