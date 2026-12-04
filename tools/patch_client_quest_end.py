"""No numbers of the battle over the results of a quest.

During a battle, the damages and the gold won float above the units: NumberParticle, in the
particle system of the game (Base.Main.ps, a layer above the popups). Once the battle is over,
the system stops moving them (they fly up and fade only while the game runs) and the last
numbers ("-183", "1500"...) stayed frozen over the results of the quest (PopupQuestFinished)
until the player came back to the village (Base.cleanScreen empties the system there).

The constructor of PopupQuestFinished now begins (after super()) with

    Base.Main.ps.cleanAll();   // as Base.cleanScreen: destroys the particles, empties the layer

a detour (patch_client_lands.detour) of `getlocal0; getlocal1; initproperty x; getlocal0;
getlocal2; initproperty y` (this.x = x; this.y = y), the code after super() where the stack is
empty, which the new code runs after the call.

Usage: python tools/patch_client_quest_end.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_quest_end.py --check <file.swf>
"""
import re
import struct
import sys
import zlib

from patch_client_battle import U30
from patch_client_isles import _rewrite
from patch_client_lands import Abc, Reader, abc_offset, detour, patch_swf, read_swf, tags

CLASS = "PopupQuestFinished"


def _names(abc, m):
	return [abc.names[Reader(g, 0).u30()] for g in m.groups()]


def _clean(abc_bytes, abc):
	"""getlex Base; getproperty Main; getproperty ps; callpropvoid cleanAll 0."""
	ps = next((m.group(0) for m in re.finditer(rb"\x60(" + U30 + rb")\x66(" + U30 + rb")\x66(" + U30 + rb")", abc_bytes)
		if _names(abc, m) == ["Base", "Main", "ps"]), None)
	clean = [m for m in abc.mn("cleanAll") if b"\x4f" + m + b"\x00" in abc_bytes]
	if ps is None or len(clean) != 1:
		raise ValueError("Base.Main.ps.cleanAll not found")
	return ps + b"\x4f" + clean[0] + b"\x00"


def _constructor(abc_bytes, abc):
	"""(body, code, match): getlocal0; constructsuper 0; then this.x = x; this.y = y (group
	"xy") or the detour that replaced it (group "detour")."""
	method = abc.iinits.get(CLASS)
	body = next((b for b in abc.bodies if b[2] == method), None)
	if body is None:
		raise ValueError(f"{CLASS}: constructor not found")
	code = abc_bytes[body[7]:body[7] + body[8]]
	found = [m for m in re.finditer(
		rb"\xd0\x49\x00(?:(?P<xy>\xd0\xd1\x68(?P<x>" + U30 + rb")\xd0\xd2\x68(?P<y>" + U30 + rb"))"
		rb"|(?P<detour>\x26\x11...\x02*\x09))", code, re.S)
		if m.group("detour") or [abc.names[Reader(m.group(g), 0).u30()] for g in "xy"] == ["x", "y"]]
	if len(found) != 1:
		raise ValueError(f"{CLASS}: unexpected constructor")
	return body, code, found[0]


def patch_abc(abc_bytes):
	report = {}
	if CLASS.encode() not in abc_bytes:
		return abc_bytes, report
	abc = Abc(abc_bytes)
	body, code, m = _constructor(abc_bytes, abc)
	if m.group("detour"):
		return abc_bytes, report
	c, appended = bytearray(code), bytearray()
	detour(c, appended, m.start("xy"), m.end("xy"), _clean(abc_bytes, abc) + m.group("xy"))
	report["particles"] = 1
	return _rewrite(abc_bytes, {body[0]: (bytes(c + appended), 3, None)}), report


def state(body):
	"""'patched', 'original' or None (no popup of the results) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if CLASS.encode() not in abc_bytes:
				continue
			try:
				return "patched" if _constructor(abc_bytes, Abc(abc_bytes))[2].group("detour") else "original"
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
		print(f"{src}: no popup of the results of the quests to patch, not written")
		return 1
	new_body, report = patch_swf(body, patch_abc)
	if state(new_body) != "patched":
		print(f"{src}: not written: {report}")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: the numbers of the battle are cleared under the results of the quests")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
