"""Shores for the hardcore islands (and the islands of the sagas), described by the game config.

The ground of a quest is made of 5 x 5 big tiles (Config.EI_TILES_IN_BIGTILE = 20 cells each):
each one shows a frame of the ground sprite of the quest (terrenodesierto.swf, terrenohielo.swf,
...): QuestInterface.getTileIdForMapPosition(index of the big tile: row * 5 + column) gives the
frame. The frames of a ground with shores (desert, ice, jungle, mineral):

     3: inside           6, 7, 8, 9: shore at the top, bottom, left, right
     5: sea              10, 11, 12, 13: corners (top-left, top-right, bottom-left, bottom-right)

The islands of the stories have a shore all around (QuestIslaTrolls1, QuestIslaHumanos...).
The hardcore islands (QuestIslaHardGeneric, also used by the islands of the sagas:
tools/patch_client_isles.py) return 0 for every big tile: the whole map is the same flat
ground, cut straight by the sea, without beach.

This tool lets the server give the big tiles of a quest with globals.SE_ISLES.tiles:

    {"<quest id>": [25 frames, row by row], ...}

QuestIslaHardGeneric.getTileIdForMapPosition returns the frame of the config, 0 (as before) for
the quests the config does not name. The sea of a tile (frame 5) cannot be walked on (the
client checks getWaterTileId), the shores can: a map must keep its units and buildings off
the sea.

One string ("tiles") is added at the end of the string pool; the method gets a new body.

Usage: python tools/patch_client_shores.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_shores.py --check <file.swf>
"""
import re
import struct
import sys
import zlib

from patch_client_battle import U30
from patch_client_isles import _pool, _rewrite, add_strings, assemble, class_methods
from patch_client_lands import Abc, abc_offset, patch_swf, read_swf, tags, u30_bytes

ORIGINAL = b"\xd0\x30\x24\x00\x48"  # getlocal0; pushscope; pushbyte 0; returnvalue


def _body(abc_bytes, abc, cls, name):
	method = class_methods(abc_bytes).get((cls, name))
	for body in abc.bodies:
		if body[2] == method:
			return body
	raise ValueError(f"{cls}.{name} not found")


def _code(abc_bytes, body):
	return abc_bytes[body[7]:body[7] + body[8]]


def _quest_entry(abc_bytes, abc):
	"""The code that reads SE_ISLES.quest[this._questId] in getTerrainTileId (patch_client_isles):
	getlex Base; getproperty Items; getproperty globals; pushstring SE_ISLES; getproperty [L]
	(dup; iffalse) pushstring quest; getproperty [L]; getlocal0; getproperty _questId; getproperty [L]"""
	code = _code(abc_bytes, _body(abc_bytes, abc, "QuestIslaHardGeneric", "getTerrainTileId"))
	m = re.match(rb"\xd0\x30(\x60" + U30 + rb"\x66" + U30 + rb"\x66" + U30 + rb")(\x2c" + U30 + rb")\x66(" + U30
		+ rb")\x2a\x12...(\x2c" + U30 + rb")\x66" + U30 + rb"(\xd0\x66" + U30 + rb")\x66" + U30, code, re.S)
	if not m:
		return None
	return {"globals": m.group(1), "isles": m.group(2), "late": m.group(3), "quest": m.group(4), "id": m.group(5)}


def patch_abc(abc_bytes):
	report = {"shores": 0}
	abc = Abc(abc_bytes)
	body = _body(abc_bytes, abc, "QuestIslaHardGeneric", "getTileIdForMapPosition")
	found = _quest_entry(abc_bytes, abc)
	if _code(abc_bytes, body) != ORIGINAL or not found:
		return abc_bytes, report
	abc_bytes, S = add_strings(abc_bytes, ["tiles"])
	abc = Abc(abc_bytes)
	body = _body(abc_bytes, abc, "QuestIslaHardGeneric", "getTileIdForMapPosition")
	L = found["late"]
	new_code = assemble([
		b"\xd0\x30",
		found["globals"] + found["isles"] + b"\x66" + L + b"\x2a", (0x12, "none"),  # SE_ISLES
		b"\x2c" + S["tiles"] + b"\x66" + L + b"\x2a", (0x12, "none"),  # .tiles
		found["id"] + b"\x66" + L + b"\x2a", (0x12, "none"),  # [this._questId]
		b"\xd1\x66" + L + b"\x2a", (0x12, "none"),  # [index of the big tile]
		b"\x73\x48",  # convert_i; returnvalue
		("label", "none"), b"\x29\x24\x00\x48",  # pop; pushbyte 0; returnvalue
	])
	report["shores"] = 1
	return _rewrite(abc_bytes, {body[0]: (new_code, 3, 2)}), report


def state(body):
	"""'patched', 'original' or None (no hardcore island) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if b"QuestIslaHardGeneric" not in abc_bytes:
				return None
			abc = Abc(abc_bytes)
			try:
				current = _code(abc_bytes, _body(abc_bytes, abc, "QuestIslaHardGeneric", "getTileIdForMapPosition"))
			except ValueError:
				return None
			return "original" if current == ORIGINAL else "patched"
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
		print(f"{src}: no hardcore island, not written")
		return 1
	new_body, report = patch_swf(body, patch_abc)
	if sum(report.values()) != 1 or state(new_body) != "patched":
		print(f"{src}: not written: {report} (needs tools/patch_client_isles.py first)")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: shores of the config {report}")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
