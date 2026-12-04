"""The weapon (projectile) of a unit, described by the game config.

The client chooses the projectile of a unit with hard-coded switches on the item id, an arrow
for every id it does not know: IsoUnit.shootProjectil (the shot) and
IsoUnit.getProjectileTypeById (the preloading of the battle). The units imported from Social
Wars (tools/import_socialwars.py) would all shoot arrows.

This tool lets the server give a projectile to any unit with globals.SE_PROJECTILES:

    {"<item id>": "<projectile>", ...}

where the projectile is the name of an effect of assets/fx (p.<name>.swf, without .swf), e.g.
"p.bullet".
1. getProjectileTypeById returns it before its switch.
2. shootProjectil, for an id its switch does not know, asks getProjectileTypeById instead of
   taking the arrow (the arrow stays the answer for every id the config does not name).
3. IsoUnit.preloadProjectiles (each unit of a battle loads its effects when it is made) loads
   it: shootProjectil finds the class of the effect by its name (getDefinitionByName), the
   file must be loaded before the first shot.

Without SE_PROJECTILES in the config, the client behaves as before.

One string is added at the end of the string pool; the code of getProjectileTypeById and
preloadProjectiles is kept as it is, after the new code (its branches are relative, it has no exception handler); the new
code of shootProjectil is appended at its end (patch_client_lands.detour).

Usage: python tools/patch_client_projectiles.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_projectiles.py --check <file.swf>
"""
import struct
import sys
import zlib

import re

from patch_client_battle import U30
from patch_client_isles import _pool, _rewrite, add_strings, assemble, class_methods
from patch_client_lands import Abc, Reader, abc_offset, detour, patch_swf, read_swf, tags, u30_bytes

KEY = "SE_PROJECTILES"


def _globals(abc_bytes, abc):
	"""getlex Base; getproperty Items; getproperty globals"""
	for b in abc.mn("Base"):
		for i in abc.mn("Items"):
			for g in abc.mn("globals"):
				code = b"\x60" + b + b"\x66" + i + b"\x66" + g
				if code in abc_bytes:
					return code
	raise ValueError("Base.Items.globals not found")


def _body(abc_bytes, abc, name="getProjectileTypeById"):
	method = class_methods(abc_bytes).get(("IsoUnit", name))
	for body in abc.bodies:
		if body[2] == method:
			return body
	raise ValueError(f"IsoUnit.{name} not found")


def _shoot(abc_bytes, abc):
	"""shootProjectil: the default case of its switch (label; getlex ProjectilesNames; getproperty
	P_ARROW; coerce_a; setlocal N; jump) and the code of the id of the unit."""
	body = _body(abc_bytes, abc, "shootProjectil")
	code = abc_bytes[body[7]:body[7] + body[8]]
	names = abc.mn("ProjectilesNames")
	arrows = abc.mn("P_ARROW")
	found = []
	for m in re.finditer(rb"\x09\x60(" + U30 + rb")\x66(" + U30 + rb")\x82(\x63" + U30 + rb")\x10", code):
		if m.group(1) in names and m.group(2) in arrows:
			found.append(m)
	# getlocal0; getproperty buildingReference; getproperty building; getproperty id
	bid = re.search(rb"\xd0\x66(" + U30 + rb")\x66(" + U30 + rb")\x66(" + U30 + rb")", code)
	refs = [abc.names[Reader(g, 0).u30()] for g in bid.groups()] if bid else None
	if len(found) != 1 or refs != ["buildingReference", "building", "id"]:
		return None
	call = [m for m in abc.mn("getProjectileTypeById") if b"\x46" + m + b"\x01" in abc_bytes]
	if not call:
		return None
	return body, code, found[0], bid.group(0), call[0]


def patch_abc(abc_bytes):
	report = {"projectile": 0, "shoot": 0, "preload": 0}
	abc = Abc(abc_bytes)
	body = _body(abc_bytes, abc)
	code = abc_bytes[body[7]:body[7] + body[8]]
	# the body ends with its exception count (0) and its traits count (0)
	if not code.startswith(b"\xd0\x30") or abc_bytes[body[7] + body[8]:body[1]] != b"\x00\x00" \
			or not _shoot(abc_bytes, abc):
		return abc_bytes, report
	abc_bytes, S = add_strings(abc_bytes, [KEY])
	abc = Abc(abc_bytes)
	body = _body(abc_bytes, abc)
	code = abc_bytes[body[7]:body[7] + body[8]]
	L = u30_bytes(_pool(abc_bytes)[4][0])  # obj[name] (public namespace)
	new_code = assemble([
		b"\xd0\x30",  # getlocal0; pushscope
		_globals(abc_bytes, abc) + b"\x2c" + S[KEY] + b"\x66" + L + b"\x2a", (0x12, "none"),
		b"\xd1\x66" + L + b"\x2a", (0x12, "unknown"),  # SE_PROJECTILES[id]
		b"\x85\x48",  # coerce_s; returnvalue
		("label", "unknown"), b"\x29", (0x10, "switch"),
		("label", "none"), b"\x29",
		("label", "switch"),
		code[2:],
	])
	changes = {body[0]: (new_code, 3, None)}
	report["projectile"] = 1

	body, code, m, unit_id, call = _shoot(abc_bytes, abc)
	c = bytearray(code)
	appended = bytearray()
	# local = this.getProjectileTypeById(this.buildingReference.building.id)
	new_code = b"\xd0" + unit_id + b"\x46" + call + b"\x01\x82" + m.group(3)
	detour(c, appended, m.start() + 1, m.end() - 1, new_code)
	changes[body[0]] = (bytes(c + appended), 3, None)
	report["shoot"] = 1

	# preloadProjectiles ends with Base.Main.projectiles.preloadProjectiles(local1); returnvoid
	body = _body(abc_bytes, abc, "preloadProjectiles")
	code = abc_bytes[body[7]:body[7] + body[8]]
	tail = re.search(rb"\x60" + U30 + rb"\x66" + U30 + rb"\x66" + U30 + rb"\xd1\x4f" + U30 + rb"\x01\x47$", code)
	if tail and code.startswith(b"\xd0\x30") and abc_bytes[body[7] + body[8]:body[1]] == b"\x00\x00":
		new_code = assemble([
			b"\xd0\x30",
			_globals(abc_bytes, abc) + b"\x2c" + S[KEY] + b"\x66" + L + b"\x2a", (0x12, "none"),
			unit_id + b"\x66" + L + b"\x2a", (0x12, "unknown"),
			b"\x82\xd5" + tail.group(0),  # coerce_a; setlocal1; preload it; returnvoid
			("label", "unknown"), b"\x29", (0x10, "original"),
			("label", "none"), b"\x29",
			("label", "original"),
			code[2:],
		])
		changes[body[0]] = (new_code, 3, 2)
		report["preload"] = 1
	return _rewrite(abc_bytes, changes), report


def state(body):
	"""'patched', 'original' or None (no unit to patch) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if b"getProjectileTypeById" not in abc_bytes:
				return None
			return "patched" if KEY.encode() in abc_bytes else "original"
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
		print(f"{src}: no unit to patch, not written")
		return 1
	new_body, report = patch_swf(body, patch_abc)
	if sum(report.values()) != 3 or state(new_body) != "patched":
		print(f"{src}: not written: {report}")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: projectiles of the config {report}")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
