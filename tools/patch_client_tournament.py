"""The weekly ranking of the tournaments numbered its first ten places from 0.

TournamentResultTabResults.drawRanking writes the key of each row of ranking.top into its rank
(`row.rank = key`). An array (the order the rows must keep, and the order of the prizes, read from
a counter of the loop) has the keys 0 to 9; an object keyed 1 to 10 keeps no order in Ruffle. The
rank is now the counter of the loop plus one, the place the prize of the row is for.

Only SocialEmpires 1.4.07 has the weekly tournament.

Usage: python tools/patch_client_tournament.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_tournament.py --check <file.swf>
"""
import re
import struct
import sys
import zlib

from patch_client_battle import U30, _detour_bodies
from patch_client_lands import Abc, abc_offset, assemble, patch_swf, read_swf, tags


def rank_code(abc_bytes, abc):
	"""(marker, region length, new code) or None.

	The region is `dup; setlocal 4; pushstring 'rank'; getlocal 8` before `setproperty [late];
	getlocal1; getlocal 4; setproperty data`; the new code pushes local 7 (the counter) plus one
	in place of local 8 (the key)."""
	for rank in abc.string("rank"):
		region = b"\x2a\x63\x04\x2c" + rank + b"\x62\x08"
		pattern = re.compile(re.escape(region) + rb"\x61" + U30 + rb"\xd1\x62\x04\x61", re.DOTALL)
		found = list(pattern.finditer(abc_bytes))
		if len(found) != 1:
			continue
		code, labels = assemble([b"\x2a\x63\x04\x2c" + rank + b"\x62\x07\x91"])  # ...; getlocal 7; increment
		return found[0].group(0), len(region), code
	return None


def patch_abc(abc_bytes):
	report = {"rank": 0}
	abc = Abc(abc_bytes)
	found = rank_code(abc_bytes, abc)
	if found is not None:
		marker, region_len, new_code = found
		# never taken: the region leaves two values (the name, the value) on the stack
		abc_bytes, report["rank"] = _detour_bodies(abc_bytes, abc, marker, region_len, new_code, dead_path=b"\x20\x20")
	return abc_bytes, report


def state(body):
	"""'patched', 'original' or None (no weekly ranking) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if b"TournamentResultTabResults" not in abc_bytes:
				return None
			return "original" if rank_code(abc_bytes, Abc(abc_bytes)) else "patched"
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
		print(f"{src}: no weekly ranking to patch, not written")
		return 1
	new_body, report = patch_swf(body, patch_abc)
	if not any(report.values()) or state(new_body) != "patched":
		print(f"{src}: not written: {report}")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: weekly ranking numbered from 1 {report}")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
