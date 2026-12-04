"""PVP honour in the game client: a lost attack earns honour for the damage done.

The battle result window computes the honour of a lost PVP attack as
round((100 - damage) / 10) * HONOR_POINT_PVP_LOSE_ATTACK: retreating at once, with no damage,
gave the most honour (50 points, more than a victory, 15), so honour ranks could be farmed.
It becomes round((0 + damage) / 10) * HONOR_POINT_PVP_LOSE_ATTACK, the formula the game
server uses (sessions.pvp_modify_victim). With the value of config/patch/3-pvp_honor.json
(1 point per 10 % of damage), a defeat earns 0 to 10 points.

Only SocialEmpires 1.4.07 has PVP honour (0.9.26b has none).

Usage: python tools/patch_client_pvp.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_pvp.py --check <file.swf>
"""
import struct
import sys
import zlib

from patch_client_lands import Abc, abc_offset, find_name_chain, patch_swf, read_swf, tags


def honour_code(abc_bytes, abc):
	"""(original, patched) code of `100 - Base.PVP.percentage` followed by `/ 10`, or None."""
	chain = find_name_chain(abc_bytes, abc, "Base", "PVP", "percentage")
	if chain is None:
		return None
	tail = b"\xa1\x24\x0a\xa3"  # subtract; pushbyte 10; divide
	return b"\x24\x64" + chain + tail, b"\x24\x00" + chain + b"\xa0\x24\x0a\xa3"  # pushbyte 0 ... add


def patch_abc(abc_bytes):
	codes = honour_code(abc_bytes, Abc(abc_bytes))
	if codes is None:
		return abc_bytes, {"honour": 0}
	original, patched = codes
	found = abc_bytes.count(original)
	if found != 1:
		return abc_bytes, {"honour": -found}
	return abc_bytes.replace(original, patched), {"honour": 1}


def state(body):
	"""'patched', 'original' or None (code not found) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			codes = honour_code(abc_bytes, Abc(abc_bytes))
			if codes is None:
				return None
			if abc_bytes.count(codes[1]) == 1 and codes[0] not in abc_bytes:
				return "patched"
			if abc_bytes.count(codes[0]) == 1:
				return "original"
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
		print(f"{src}: the honour code was not found, not written")
		return 1
	new_body, report = patch_swf(body, patch_abc)
	if report != {"honour": 1}:
		print(f"{src}: not written: {report}")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: PVP honour fixed")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
