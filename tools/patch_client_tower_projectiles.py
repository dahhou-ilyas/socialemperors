"""The weapon (projectile) of a tower, described by the game config.

A building that attacks (tower, castle, fortress) chooses its projectile with hard-coded
switches on its item id, an arrow for every id they do not know: IsoBuilding.Update (the shot)
and IsoBuilding.preloadProjectiles (the preloading of the battle). The turrets imported from
Social Wars (tools/import_socialwars.py) would shoot arrows.

This tool makes the default case of both switches read globals.SE_PROJECTILES first, the same
table as the units (tools/patch_client_projectiles.py, which must be applied before: it adds
the string SE_PROJECTILES):

    {"<item id>": "<projectile>", ...}

where the projectile is the name of an effect of assets/fx (e.g. "p.bulletBig"). The arrow
stays the answer for every id the config does not name; the towers of the game keep their
weapons (their ids have their own cases).

The default case (label; getlex ProjectilesNames; getproperty P_ARROW; coerce; setlocal; jump)
becomes a branch to new code appended at the end of the method (patch_client_lands.detour),
which jumps back to the jump of the case.

Projectiles.preloadProjectiles loads the effects of an array (for each: a ProjectileDefinition
or a name); the switches give it one name, a String, in which it finds nothing to load: an
effect of the config would not be loaded before the first shot (getDefinitionByName fails,
Error #1065). Its code now begins with `if (arg is String) arg = [arg];` (the units of
tools/patch_client_projectiles.py are preloaded the same way).

Usage: python tools/patch_client_tower_projectiles.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_tower_projectiles.py --check <file.swf>
"""
import re
import struct
import sys
import zlib

from patch_client_battle import U30
from patch_client_isles import _pool, _rewrite, assemble, class_methods
from patch_client_lands import Abc, Reader, abc_offset, detour, patch_swf, read_swf, tags, u30_bytes
from patch_client_projectiles import KEY, _globals

METHODS = ("Update", "preloadProjectiles")


def _body(abc_bytes, abc, name):
	method = class_methods(abc_bytes).get(("IsoBuilding", name))
	for body in abc.bodies:
		if body[2] == method:
			return body
	raise ValueError(f"IsoBuilding.{name} not found")


def _default(abc_bytes, abc, name):
	"""(body, code, match of the default case, code of the building id) or None."""
	body = _body(abc_bytes, abc, name)
	code = abc_bytes[body[7]:body[7] + body[8]]
	names, arrows = abc.mn("ProjectilesNames"), abc.mn("P_ARROW")
	found = [m for m in re.finditer(
		rb"\x09\x60(" + U30 + rb")\x66(" + U30 + rb")([\x82\x85])(\x63" + U30 + rb"|[\xd4-\xd7])\x10", code)
		if m.group(1) in names and m.group(2) in arrows]
	# getlocal0; getproperty buildingReference; getproperty building; getproperty id
	bid = [b for b in re.finditer(rb"\xd0\x66(" + U30 + rb")\x66(" + U30 + rb")\x66(" + U30 + rb")", code)
		if [abc.names[Reader(g, 0).u30()] for g in b.groups()] == ["buildingReference", "building", "id"]]
	if len(found) != 1 or not bid:
		return None
	return body, code, found[0], bid[0].group(0)


def _wrap(abc_bytes, abc):
	"""(body, new code) of Projectiles.preloadProjectiles, None if it is already patched."""
	method = class_methods(abc_bytes).get(("Projectiles", "preloadProjectiles"))
	body = next((b for b in abc.bodies if b[2] == method), None)
	if body is None:
		raise ValueError("Projectiles.preloadProjectiles not found")
	code = abc_bytes[body[7]:body[7] + body[8]]
	strings = [s for s in abc.mn("String") if b"\x60" + s + b"\xb3" in code]  # getlex String; istypelate
	if not code.startswith(b"\xd0\x30") or abc_bytes[body[7] + body[8]:body[1]] != b"\x00\x00" or not strings:
		raise ValueError("Projectiles.preloadProjectiles: unexpected code")
	test = b"\xd1\x60" + strings[0] + b"\xb3"  # getlocal1; getlex String; istypelate
	if code[2:].startswith(test):
		return None
	return body, assemble([
		b"\xd0\x30", test, (0x12, "keep"),
		b"\xd1\x56\x01\xd5",  # getlocal1; newarray 1; setlocal1
		("label", "keep"),
		code[2:],
	])


def _key_string(abc_bytes):
	"""Index (u30 bytes) of the string SE_PROJECTILES in the string pool."""
	strings = _pool(abc_bytes)[3]
	for i, s in enumerate(strings):
		if s == KEY:
			return u30_bytes(i)
	return None


def patch_abc(abc_bytes):
	report = {m: 0 for m in METHODS + ("wrap",)}
	abc = Abc(abc_bytes)
	key = _key_string(abc_bytes)
	if key is None:
		return abc_bytes, report
	L = u30_bytes(_pool(abc_bytes)[4][0])  # obj[name] (public namespace)
	changes = {}
	for name in METHODS:
		found = _default(abc_bytes, abc, name)
		if not found:
			continue
		body, code, m, building_id = found
		original = code[m.start() + 1:m.end() - 1]  # getlex; getproperty; coerce; setlocal
		store = m.group(3) + m.group(4)
		new_code = assemble([
			_globals(abc_bytes, abc) + b"\x2c" + key + b"\x66" + L + b"\x2a", (0x12, "none"),
			building_id + b"\x66" + L + b"\x2a", (0x12, "unknown"),  # SE_PROJECTILES[id]
			b"\x85" + store[1:], (0x10, "end"),  # coerce_s; setlocal
			("label", "unknown"), b"\x29", (0x10, "arrow"),
			("label", "none"), b"\x29",
			("label", "arrow"), original,
			("label", "end"),
		])
		c = bytearray(code)
		appended = bytearray()
		detour(c, appended, m.start() + 1, m.end() - 1, new_code)
		changes[body[0]] = (bytes(c + appended), 4, None)
		report[name] = 1
	wrap = _wrap(abc_bytes, abc)
	if wrap:
		changes[wrap[0][0]] = (wrap[1], 3, None)
		report["wrap"] = 1
	return _rewrite(abc_bytes, changes), report


def state(body):
	"""'patched', 'original' or None (nothing to patch) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if b"IsoBuilding" not in abc_bytes:
				return None
			abc = Abc(abc_bytes)
			try:
				left = [n for n in METHODS if _default(abc_bytes, abc, n)]
				if _wrap(abc_bytes, abc):
					left.append("wrap")
			except ValueError:
				return None
			return "original" if left else "patched"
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
		print(f"{src}: no tower to patch, not written")
		return 1
	new_body, report = patch_swf(body, patch_abc)
	if state(new_body) != "patched":
		print(f"{src}: not written: {report} (needs tools/patch_client_projectiles.py first)")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: projectiles of the towers from the config {report}")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
