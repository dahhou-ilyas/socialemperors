"""One more page in the map of the quests.

The map of the quests (PopupQuestsManager) is a strip of pages (quests_manager_img_<n>.jpg of
assets/images_new, PAGE_WIDTH = 723 pixels each) scrolled with two arrows. Its constructor
loads the pages 1 to maxScroll, and the arrows stop at maxScroll: an instance variable of the
class whose default value is 7, the pages of the original game.

The islands of the Steel Rift (config/content/saga_rift.json) are on an eighth page
(quests_manager_img_8.jpg, painted by tools/make_rift_page.py). This tool gives maxScroll the
default value 8: the value of the variable is an index in the pool of integers of the ABC
block, the index of the integer 8 (already in the pool) replaces the index of 7.

Usage: python tools/patch_client_quest_pages.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_quest_pages.py --check <file.swf>
"""
import struct
import sys
import zlib

from patch_client_lands import Reader, abc_offset, patch_swf, read_swf, tags, u30_bytes

CLASS, SLOT = "PopupQuestsManager", "maxScroll"
ORIGINAL, PAGES = 7, 8


def _slot(abc):
	"""(position of the value index, value index, pool of integers) of PopupQuestsManager.maxScroll."""
	r = Reader(abc, 4)
	ints = [0] + [r.u30() for _ in range(max(0, r.u30() - 1))]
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
	found = None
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
			if kind & 0x0F in (0, 6):
				r.u30(); r.u30()
				pos = r.pos
				index = r.u30()
				if index:
					r.u8()
				if cname == CLASS and tname == SLOT:
					found = (pos, index, ints)
			else:
				r.u30(); r.u30()
			if kind & 0x40:
				for _ in range(r.u30()):
					r.u30()
	return found


def patch_abc(abc_bytes):
	report = {"pages": 0}
	found = _slot(abc_bytes)
	if not found:
		return abc_bytes, report
	pos, index, ints = found
	if ints[index] != ORIGINAL or PAGES not in ints:
		return abc_bytes, report
	old, new = u30_bytes(index), u30_bytes(ints.index(PAGES))
	if len(old) != len(new):
		return abc_bytes, report
	report["pages"] = 1
	return abc_bytes[:pos] + new + abc_bytes[pos + len(old):], report


def state(body):
	"""'patched', 'original' or None (no map of the quests) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if CLASS.encode() not in abc_bytes:
				continue
			found = _slot(abc_bytes)
			if not found:
				return None
			value = found[2][found[1]]
			return "patched" if value == PAGES else "original" if value == ORIGINAL else None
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
	print(f"{dst}: {PAGES} pages in the map of the quests")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
