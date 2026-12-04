"""Two errors of the battle code of the game client, thrown again and again in every battle.

1. IAWithAgro keeps the attackers of a unit in arThreat ({unit, aggro}). A defence tower is an
   attacker too, but addThreat and removeThreat read each entry as an IsoUnit: with a tower in the
   list, both threw a TypeError ("cannot convert IsoBuilding to IsoUnit"). They are called by
   BeingAttacked and TargetDead, from IsoFightingElement.kill: the death of a unit hit by a tower
   stopped half-way (aggro not updated, the rest of kill not run). The entries are now read as
   any object (coerce_a in place of coerce IsoUnit: same size); the code only compares them.
2. IADragon.fireEgg, the timer of the dragons that throw eggs, kept running after the dragon was
   gone and read the height of its missing picture at each tick (TypeError #1009). It now does
   nothing when the dragon has no picture.
3. IADragon.activatePhase2, the timer that sends a dragon on a bombing run, also ran after the
   dragon was gone (TypeError #1009 in getRandomStartBombingPosition: no buildingReference), in
   the arena of the tournaments above all. It now does nothing when the dragon has no
   buildingReference.

Flash threw the same errors (the release player hides them). SocialEmpires 1.4.07 and 0.9.26b
have the same code.

Usage: python tools/patch_client_battle.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_battle.py --check <file.swf>
"""
import re
import struct
import sys
import zlib

from patch_client_lands import Abc, abc_offset, assemble, detour, patch_swf, read_swf, tags, u30_bytes

U30 = rb"(?:[\x80-\xff]{0,4}[\x00-\x7f])"


def threat_codes(abc_bytes, abc):
	"""[(original, patched)] of `getproperty unit; coerce IsoUnit; dup; setlocal 4|5; getlocal1; ifne`."""
	found = []
	for local in (4, 5):
		for unit in abc.mn("unit"):
			for iso in abc.mn("IsoUnit"):
				old = b"\x66" + unit + b"\x80" + iso + b"\x2a\x63" + bytes([local]) + b"\xd1\x14"
				if abc_bytes.count(old) == 1:
					new = b"\x66" + unit + b"\x82" + b"\x02" * len(iso) + b"\x2a\x63" + bytes([local]) + b"\xd1\x14"
					found.append((old, new))
	return found


def egg_code(abc_bytes, abc):
	"""(region at the start of IADragon.fireEgg, new code) or None.

	The region is `getlex uUnit; getproperty ghostBuilding; getlex Constants;
	getproperty ANIMATION_ATTACKING`; the new code returns first when uUnit.bmd is null."""
	for unit in abc.mn("uUnit"):
		for ghost in abc.mn("ghostBuilding"):
			for constants in abc.mn("Constants"):
				for anim in abc.mn("ANIMATION_ATTACKING"):
					region = b"\x60" + unit + b"\x66" + ghost + b"\x60" + constants + b"\x66" + anim
					if abc_bytes.count(region + b"\x24\x05\xa2") != 1:
						continue
					at = abc_bytes.index(region)
					# getlex uUnit; getproperty bmd; getlex DisplayObjectContainer; istypelate
					bmd = re.compile(re.escape(b"\x60" + unit) + rb"\x66(" + U30 + rb")\x60" + U30 + rb"\xb3", re.DOTALL)
					m = bmd.search(abc_bytes, at, at + 80)
					if not m:
						return None
					code, labels = assemble([
						b"\x60" + unit + b"\x66" + m.group(1), (0x11, "alive"), b"\x47",  # if (!uUnit.bmd) return
						("label", "alive"),
						region,
					])
					return region, code
	return None


def bomb_code(abc_bytes, abc):
	"""(region in IADragon.activatePhase2, new code) or None.

	The region is `getlocal0; callproperty getRandomStartBombingPosition 0; coerce Object; setlocal2`
	(followed by getlex uUnit); the new code returns first when uUnit or uUnit.buildingReference is null."""
	for name in abc.mn("getRandomStartBombingPosition"):
		for obj in abc.mn("Object"):
			region = b"\xd0\x46" + name + b"\x00\x80" + obj + b"\xd6"
			for unit in abc.mn("uUnit"):
				if abc_bytes.count(region + b"\x60" + unit) != 1:
					continue
				for ref in abc.mn("buildingReference"):
					if (b"\x60" + unit + b"\x66" + ref) not in abc_bytes:
						continue
					code, labels = assemble([
						b"\x60" + unit, (0x12, "dead"),                      # if (!uUnit) return
						b"\x60" + unit + b"\x66" + ref, (0x11, "alive"),     # if (!uUnit.buildingReference) return
						("label", "dead"), b"\x47",
						("label", "alive"),
						region,
					])
					return region, code
	return None


def _detour_bodies(abc_bytes, abc, marker, region_len, new_code, dead_path=b""):
	"""Detours the region (marker[:region_len]) of the one method body holding `marker`."""
	out = bytearray()
	last = 0
	count = 0
	for start, end, method, max_stack, local_count, init_scope, max_scope, code_start, code_len in abc.bodies:
		code = bytearray(abc_bytes[code_start:code_start + code_len])
		at = code.find(marker)
		if at < 0:
			continue
		appended = bytearray()
		detour(code, appended, at, at + region_len, new_code, dead_path=dead_path)
		body = bytes(code + appended)
		out += abc_bytes[last:start]
		out += u30_bytes(method) + u30_bytes(max_stack) + u30_bytes(local_count)
		out += u30_bytes(init_scope) + u30_bytes(max_scope) + u30_bytes(len(body)) + body
		out += abc_bytes[code_start + code_len:end]
		last = end
		count += 1
	out += abc_bytes[last:]
	return bytes(out), count


def patch_abc(abc_bytes):
	"""Applies the fixes still missing; the report counts the ones applied now."""
	report = {"threat": 0, "egg": 0, "bomb": 0}
	abc = Abc(abc_bytes)
	threats = threat_codes(abc_bytes, abc)
	if len(threats) == 2:
		for old, new in threats:
			abc_bytes = abc_bytes.replace(old, new)
		report["threat"] = 2
	egg = egg_code(abc_bytes, abc)
	if egg is not None:
		region, new_code = egg
		# never taken: the region leaves two values (the clip, the frame base) on the stack
		abc_bytes, report["egg"] = _detour_bodies(abc_bytes, abc, region + b"\x24\x05\xa2", len(region), new_code,
			dead_path=b"\x20\x20")
		abc = Abc(abc_bytes)
	bomb = bomb_code(abc_bytes, abc)
	if bomb is not None:
		region, new_code = bomb
		# the region leaves the stack as it found it
		abc_bytes, report["bomb"] = _detour_bodies(abc_bytes, abc, region + b"\x60", len(region), new_code)
	return abc_bytes, report


def state(body):
	"""'patched', 'original' or None (no IAWithAgro) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if b"IAWithAgro" not in abc_bytes or b"fireEgg" not in abc_bytes:
				return None
			abc = Abc(abc_bytes)
			if threat_codes(abc_bytes, abc) or egg_code(abc_bytes, abc) or bomb_code(abc_bytes, abc):
				return "original"
			return "patched"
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
		print(f"{src}: no battle code to patch, not written")
		return 1
	new_body, report = patch_swf(body, patch_abc)
	if not any(report.values()) or state(new_body) != "patched":
		print(f"{src}: not written: {report}")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: battle errors fixed {report}")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
