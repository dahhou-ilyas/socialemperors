"""Open the outer ring of the island in the game client.

The map is a 5 x 5 grid of land plots (1..25, plot 13 is the centre). The client builds
the list of plots that can be bought with a hardcoded array, the 3 x 3 square around
the centre:

    availableGrid = new Array(7, 8, 9, 12, 14, 17, 18, 19);

It does it twice (when the base is created and in Base.prepareAvailableGrid). This tool
replaces both arrays with every plot of the grid but the centre, so the 16 plots of the
outer ring (the Frontier) can be bought like the others. The game server limits what can
be bought (see expansion_prices and cmd_expand).

The client also marks the plots of the border with a negative number, so they are never
shown for sale nor as owned land; that `negate` instruction becomes a `nop`.

The method bodies are not shifted: new code that builds the new array is appended at the
end of the method and jumps back to a label; the original instructions are rewritten in
place, with the same size, as a branch to the new code (pushtrue; iftrue) followed by a
valid path that is never taken.

Usage: python tools/patch_client_lands.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_lands.py --check <file.swf>
"""
import struct
import sys
import zlib

PLOTS = [p for p in range(1, 26) if p != 13]
ORIGINAL = bytes([0x24, 7, 0x24, 8, 0x24, 9, 0x24, 12, 0x24, 14, 0x24, 17, 0x24, 18])

# Base.setUpGrid gives the plots of the border a negative number (-(y * 5 + x + 1)): they are
# drawn as land that is never for sale and never owned. `negate` becomes `nop`:
# pushbyte 5; multiply; getlocal1; add; pushbyte 1; add; negate; newobject 5
BORDER = bytes.fromhex("2405a2d1a02401a0905505")
BORDER_OPEN = bytes.fromhex("2405a2d1a02401a0025505")


class Reader:
	def __init__(self, data, pos=0):
		self.data = data
		self.pos = pos

	def u8(self):
		v = self.data[self.pos]
		self.pos += 1
		return v

	def u30(self):
		result = 0
		for shift in range(0, 35, 7):
			b = self.u8()
			result |= (b & 0x7F) << shift
			if not b & 0x80:
				break
		return result

	def skip(self, n):
		self.pos += n

	def string(self):
		self.skip(self.u30())


def u30_bytes(v):
	out = bytearray()
	while True:
		b = v & 0x7F
		v >>= 7
		if v:
			out.append(b | 0x80)
		else:
			out.append(b)
			return bytes(out)


def s24_bytes(v):
	return struct.pack("<i", v)[:3]


def method_bodies(abc):
	"""Yield (start, end, max_stack, local_count, init_scope, max_scope, code_start, code_len) for each method body."""
	r = Reader(abc, 4)
	n = r.u30()
	for _ in range(max(0, n - 1)):
		r.u30()  # int (s32, same encoding length)
	n = r.u30()
	for _ in range(max(0, n - 1)):
		r.u30()
	n = r.u30()
	r.skip(8 * max(0, n - 1))
	n = r.u30()
	for _ in range(max(0, n - 1)):
		r.string()
	n = r.u30()
	for _ in range(max(0, n - 1)):
		r.u8()
		r.u30()
	n = r.u30()
	for _ in range(max(0, n - 1)):
		for _ in range(r.u30()):
			r.u30()
	n = r.u30()
	for _ in range(max(0, n - 1)):
		kind = r.u8()
		if kind in (0x07, 0x0D, 0x09, 0x0E):
			r.u30(); r.u30()
		elif kind in (0x0F, 0x10, 0x1B, 0x1C):
			r.u30()
		elif kind in (0x11, 0x12):
			pass
		elif kind == 0x1D:
			r.u30()
			for _ in range(r.u30()):
				r.u30()
		else:
			raise ValueError(f"unknown multiname kind {kind:#x}")
	methods = r.u30()
	for _ in range(methods):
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

	def traits():
		for _ in range(r.u30()):
			r.u30()
			kind = r.u8()
			k = kind & 0x0F
			if k in (0, 6):
				r.u30(); r.u30()
				if r.u30():
					r.u8()
			elif k in (1, 2, 3, 4, 5):
				r.u30(); r.u30()
			else:
				raise ValueError(f"unknown trait kind {k}")
			if kind & 0x40:
				for _ in range(r.u30()):
					r.u30()

	classes = r.u30()
	for _ in range(classes):
		r.u30(); r.u30()
		flags = r.u8()
		if flags & 0x08:
			r.u30()
		for _ in range(r.u30()):
			r.u30()
		r.u30()
		traits()
	for _ in range(classes):
		r.u30()
		traits()
	for _ in range(r.u30()):
		r.u30()
		traits()
	for _ in range(r.u30()):
		start = r.pos
		r.u30()
		max_stack = r.u30()
		local_count = r.u30()
		init_scope = r.u30()
		max_scope = r.u30()
		code_len = r.u30()
		code_start = r.pos
		r.skip(code_len)
		for _ in range(r.u30()):
			for _ in range(5):
				r.u30()
		traits()
		yield start, r.pos, max_stack, local_count, init_scope, max_scope, code_start, code_len


def patch_code(code):
	"""Return (new code, number of arrays replaced)."""
	code = bytearray(code)
	appended = bytearray()
	count = 0
	pos = 0
	while True:
		found = code.find(ORIGINAL, pos)
		if found < 0:
			break
		pos = found + len(ORIGINAL)
		start = found - 2  # findpropstrict Array (0x5d, 1 byte multiname index)
		if start < 0 or code[start] != 0x5D or code[start + 1] & 0x80:
			continue
		if code[found + 4:found + 6] != bytes([0x24, 9]):
			continue
		array_mn = code[start + 1]
		construct = code.find(bytes([0x4A, array_mn, 8]), pos, pos + 40)
		if construct < 0 or bytes([0x24, 19]) not in code[pos:construct]:
			continue
		store = construct + 3  # setproperty / initproperty availableGrid
		if code[store] not in (0x61, 0x68):
			continue
		r = Reader(code, store + 1)
		r.u30()
		resume = r.pos
		store_op = bytes(code[store:resume])
		size = resume - start
		if size < 16:
			continue
		target = len(code) + len(appended)
		# new code, appended at the end: build the full array, store it, jump back to the label
		block = bytearray([0x5D, array_mn])
		for plot in PLOTS:
			block += bytes([0x24, plot])
		block += bytes([0x4A, array_mn]) + u30_bytes(len(PLOTS)) + store_op
		block += b"\x10" + s24_bytes((resume - 1) - (target + len(block) + 4))
		block += b"\x47"  # never reached: a branch cannot be the last instruction for Ruffle
		appended += block
		# original place, same size: pushtrue; iftrue <new code>; then a valid path that is never
		# taken (an array of zeros, padded with nop) and a label: the target of a backward branch
		# must be a label instruction (AVM2 verifier, Ruffle included).
		values = [0] * min(8, (size - 14) // 2)
		region = bytearray([0x26, 0x11]) + s24_bytes(target - (start + 5)) + bytes([0x5D, array_mn])
		for v in values:
			region += bytes([0x24, v])
		region += bytes([0x4A, array_mn]) + u30_bytes(len(values)) + store_op
		region += b"\x02" * (size - 1 - len(region)) + b"\x09"
		code[start:resume] = region
		count += 1
	return bytes(code + appended), count


def patch_abc(abc):
	out = bytearray()
	last = 0
	total = 0
	for start, end, max_stack, local_count, init_scope, max_scope, code_start, code_len in method_bodies(abc):
		code = abc[code_start:code_start + code_len]
		if ORIGINAL not in code:
			continue
		new_code, count = patch_code(code)
		if not count:
			continue
		total += count
		r = Reader(abc, start)
		method = r.u30()
		out += abc[last:start]
		out += u30_bytes(method) + u30_bytes(max_stack + len(PLOTS)) + u30_bytes(local_count)
		out += u30_bytes(init_scope) + u30_bytes(max_scope) + u30_bytes(len(new_code)) + new_code
		out += abc[code_start + code_len:end]
		last = end
	out += abc[last:]
	if out.count(BORDER) == 1:
		out = out.replace(BORDER, BORDER_OPEN)
		total += 1
	return bytes(out), total


def read_swf(path):
	data = open(path, "rb").read()
	if data[:3] == b"CWS":
		return data[:3], data[3], zlib.decompress(data[8:])
	if data[:3] == b"FWS":
		return data[:3], data[3], data[8:]
	raise ValueError("unsupported SWF (only FWS and CWS)")


def tags(body):
	nbits = body[0] >> 3
	pos = (5 + nbits * 4 + 7) // 8 + 4
	yield None, 0, pos, pos
	while pos < len(body):
		head = struct.unpack_from("<H", body, pos)[0]
		code, length = head >> 6, head & 0x3F
		hdr = 2
		if length == 0x3F:
			length = struct.unpack_from("<I", body, pos + 2)[0]
			hdr = 6
		yield code, pos, pos + hdr, pos + hdr + length
		pos += hdr + length
		if code == 0:
			break


def abc_offset(body, start, end, code):
	if code == 72:
		return start
	pos = start + 4
	while body[pos] != 0:
		pos += 1
	return pos + 1


def patch_swf(body):
	out = bytearray()
	total = 0
	for code, tag_start, start, end in tags(body):
		if code is None:
			out += body[:end]
			continue
		if code in (72, 82):
			off = abc_offset(body, start, end, code)
			new_abc, count = patch_abc(body[off:end])
			if count:
				total += count
				payload = body[start:off] + new_abc
				out += struct.pack("<HI", (code << 6) | 0x3F, len(payload)) + payload
				continue
		out += body[tag_start:end]
	return bytes(out), total


def count_arrays(body):
	plots_now = bytes(b for p in PLOTS for b in (0x24, p))
	n_old = n_new = 0
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			chunk = body[start:end]
			n_old += chunk.count(ORIGINAL) + chunk.count(BORDER)
			n_new += chunk.count(plots_now) + chunk.count(BORDER_OPEN)
	return n_old, n_new


def main(argv):
	if len(argv) >= 2 and argv[0] == "--check":
		_, _, body = read_swf(argv[1])
		n_old, n_new = count_arrays(body)
		print(f"{argv[1]}: {n_new} changes found, {n_old} original places left")
		return 0 if n_new == 3 and n_old == 0 else 1
	if not argv:
		print(__doc__)
		return 2
	src = argv[0]
	dst = argv[1] if len(argv) > 1 else src
	sig, version, body = read_swf(src)
	n_old, n_new = count_arrays(body)
	if n_new and not n_old:
		print(f"{src}: already patched")
		return 0
	new_body, total = patch_swf(body)
	if total != 3:
		print(f"{src}: expected 2 land lists and the border, found {total} places; not written")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: land lists and border opened ({len(PLOTS) + 1} plots)")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
