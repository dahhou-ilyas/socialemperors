"""Game windows that do not fit in the game area are moved and scaled down into it.

PopupManager.centerPopups puts the origin of every window at the centre of the stage. Some
windows do not fit: the event window of the Easter Dragon lost its title and most of its close
button at the top (its origin is not at its centre). After centring a window, centerPopups now
scales it down when it is taller than the stage (to 96 % of the stage height), then moves it
down when its top is above the stage. Windows that fit are not changed.

Only SocialEmpires 1.4.07 has these windows (0.9.26b has no event window).

Usage: python tools/patch_client_popups.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_popups.py --check <file.swf>
"""
import re
import struct
import sys
import zlib

from patch_client_lands import Abc, abc_offset, assemble, detour, patch_swf, read_swf, tags, u30_bytes

EXTRA_STACK = 4


def common(abc_bytes, abc, name, pre, post=b""):
	"""The multiname called `name` used most often as pre + name + post, or None."""
	found = [(abc_bytes.count(pre + m + post), m) for m in abc.mn(name)]
	found = [f for f in found if f[0]]
	return max(found)[1] if found else None


def center_code(abc_bytes, abc):
	"""(pattern, region length, new code builder) of centerPopups or None.

	The pattern is `mc.x = dims.width / 2; mc.y = dims.height / 2` (mc: local 3, dims: local 1,
	the object of Main.getStageDimensions); the region is its second half."""
	names = {}
	for name, pre, post in (("height", b"\x66", b""), ("x", b"\x61", b""), ("y", b"\x61", b""),
			("stage", b"\x66", b""), ("stageHeight", b"\x66", b""), ("getBounds", b"\x46", b"\x01"),
			("scaleX", b"\x61", b""), ("scaleY", b"\x61", b"")):
		names[name] = common(abc_bytes, abc, name, pre, post)
		if names[name] is None:
			return None
	names["y_get"] = common(abc_bytes, abc, "y", b"\x66")
	if names["y_get"] is None:
		return None
	u30 = rb"[\x80-\xff]{0,4}[\x00-\x7f]"
	half = lambda pos: rb"\xd3\xd1\x66" + u30 + rb"\x24\x02\xa3\x61" + re.escape(names[pos])
	found = list(re.finditer(half("x") + b"(" + half("y") + b")", abc_bytes, re.DOTALL))
	if len(found) != 1:
		return None
	pattern = found[0].group(0)
	region = found[0].group(1)

	def new_code(local):
		get, set_ = bytes([0x62, local]), bytes([0x63, local])
		stage = b"\xd3\x66" + names["stage"]
		bounds = b"\xd3" + stage + b"\x46" + names["getBounds"] + b"\x01" + set_  # b = mc.getBounds(mc.stage)
		height, y = b"\x66" + names["height"], b"\x66" + names["y_get"]
		code, labels = assemble([
			region,
			stage, (0x12, "done"),  # if (mc.stage)
			bounds,
			get + height + stage + b"\x66" + names["stageHeight"], (0x0E, "fits"),  # if (b.height > stageHeight)
			# s = mc.scaleY * stageHeight * 24 / 25 / b.height; mc.scaleX = mc.scaleY = s
			b"\xd3\x66" + names["scaleY"] + stage + b"\x66" + names["stageHeight"] + b"\xa2",
			b"\x24\x18\xa2\x24\x19\xa3" + get + height + b"\xa3",
			b"\x2a\xd3\x2b\x61" + names["scaleX"] + b"\xd3\x2b\x61" + names["scaleY"],
			bounds,
			("label", "fits"),
			get + y + b"\x24\x00", (0x0C, "done"),  # if (b.y < 0)
			# mc.y -= b.y * mc.height / b.height (b is in stage pixels, mc.y in its parent units)
			b"\xd3\xd3" + y + get + y + b"\xd3" + height + b"\xa2" + get + height + b"\xa3\xa1\x61" + names["y"],
			("label", "done"),
		])
		return code

	return pattern, len(pattern) - len(region), len(region), new_code


def patch_abc(abc_bytes):
	abc = Abc(abc_bytes)
	found = center_code(abc_bytes, abc)
	if found is None:
		return abc_bytes, {"center": 0}
	pattern, offset, size, new_code = found
	out = bytearray()
	last = 0
	count = 0
	for start, end, method, max_stack, local_count, init_scope, max_scope, code_start, code_len in abc.bodies:
		code = bytearray(abc_bytes[code_start:code_start + code_len])
		at = code.find(pattern)
		if at < 0:
			continue
		appended = bytearray()
		detour(code, appended, at + offset, at + offset + size, new_code(local_count))
		body = bytes(code + appended)
		out += abc_bytes[last:start]
		out += u30_bytes(method) + u30_bytes(max_stack + EXTRA_STACK) + u30_bytes(local_count + 1)
		out += u30_bytes(init_scope) + u30_bytes(max_scope) + u30_bytes(len(body)) + body
		out += abc_bytes[code_start + code_len:end]
		last = end
		count += 1
	out += abc_bytes[last:]
	return bytes(out), {"center": count}


def state(body):
	"""'patched', 'original' or None (no PopupManager.centerPopups) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if b"centerPopups" not in abc_bytes or b"PopupSpecialDayOffer" not in abc_bytes:
				return None
			return "original" if center_code(abc_bytes, Abc(abc_bytes)) else "patched"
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
		print(f"{src}: no event windows, not written")
		return 1
	new_body, report = patch_swf(body, patch_abc)
	if report != {"center": 1}:
		print(f"{src}: not written: {report}")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: tall windows fit in the game area")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
