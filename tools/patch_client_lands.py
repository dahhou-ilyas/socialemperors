"""Open the Frontier: the outer ring of the island in the game client.

The map is a 5 x 5 grid of land plots (1..25, plot 13 is the centre). The original client
only sells the 3 x 3 square around the centre and treats the 16 plots of the border as
scenery. This tool changes the client so the border plots behave like the others:

1. Base.<init> and Base.prepareAvailableGrid build the plots for sale with a hardcoded
   array, new Array(7, 8, 9, 12, 14, 17, 18, 19): it becomes every plot but the centre.
2. Base.setUpGrid numbers the border plots -(y * 5 + x + 1), so they are never shown for
   sale nor as owned: the `negate` becomes a `nop`.
3. Base.arLargeTiles, used to check where a building can be placed (IsoEngine.zonaLibre),
   has negative numbers for the border plots: they become positive.
4. MapInitializer spawns resources and animals on the border plots too (arBorderTiles), which
   can now be owned: they spawn on the free plots only (arAvailableAndBorderTiles, built from
   availableGrid, the plots for sale).
   Troll assaults still come from the edges of the map (arBorderTiles is kept).
5. Idle trolls and the pumpkin spawn on the free plots of the outer ring, as on the original
   island, then on any free plot once the ring is owned (SpawnSubcatFuncCluster, given no
   plots); nothing spawns when every plot is owned.
6. MapInitializer.spawnInit no longer calls cleanBorderTiles, which sold every building and
   sent every unit of the outer ring to the warehouse each time the map was loaded.
7. Base.clickOverPurchaseTile: a plot is the neighbour of the plot on its left or right only
   on the same row (on the 5 x 5 island, plot 5 passed for the neighbour of plot 6).

The game server limits what can be bought (expansion_prices, cmd_expand).

Method bodies are never shifted. Same-size changes are made in place. Longer code is
appended at the end of the method; the original instructions become, with the same size,
a branch to it (pushtrue; iftrue) followed by a valid path that is never taken and a
label, where the new code jumps back (the target of a backward branch must be a label
for the AVM2 verifier, Ruffle included).

Usage: python tools/patch_client_lands.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_lands.py --check <file.swf>
"""
import struct
import sys
import zlib

PLOTS = [p for p in range(1, 26) if p != 13]
ORIGINAL_PLOTS = bytes([0x24, 7, 0x24, 8, 0x24, 9, 0x24, 12, 0x24, 14, 0x24, 17, 0x24, 18])
NEW_PLOTS = bytes(b for p in PLOTS for b in (0x24, p))

# pushbyte 5; multiply; getlocal1; add; pushbyte 1; add; negate; newobject 5
BORDER = bytes.fromhex("2405a2d1a02401a0905505")
BORDER_OPEN = bytes.fromhex("2405a2d1a02401a0025505")


# SpawnSubcatFuncCluster: if (count == 0) return result;
SPAWN_GUARD_ORIGINAL = bytes.fromhex("d3240014030000620848")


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

	def s24(self):
		v = self.data[self.pos] | self.data[self.pos + 1] << 8 | self.data[self.pos + 2] << 16
		self.pos += 3
		return v - (1 << 24) if v & 0x800000 else v

	def skip(self, n):
		self.pos += n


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


class Abc:
	"""The parts of an ABC block this tool needs: multiname names and method bodies."""

	def __init__(self, abc):
		self.abc = abc
		r = Reader(abc, 4)
		for size in (None, None):
			for _ in range(max(0, r.u30() - 1)):
				r.u30()
		r.skip(8 * max(0, r.u30() - 1))
		strings = [""]
		for _ in range(max(0, r.u30() - 1)):
			n = r.u30()
			strings.append(abc[r.pos:r.pos + n].decode("utf-8", "replace"))
			r.skip(n)
		self.strings = strings
		for _ in range(max(0, r.u30() - 1)):
			r.u8(); r.u30()
		for _ in range(max(0, r.u30() - 1)):
			for _ in range(r.u30()):
				r.u30()
		self.names = [None]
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
			elif kind in (0x11, 0x12):
				pass
			elif kind == 0x1D:
				r.u30()
				for _ in range(r.u30()):
					r.u30()
			else:
				raise ValueError(f"unknown multiname kind {kind:#x}")
			self.names.append(name)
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
		self.iinits = {}  # {class name: method index of its constructor}
		for _ in range(classes):
			name = r.u30(); r.u30()
			if r.u8() & 0x08:
				r.u30()
			for _ in range(r.u30()):
				r.u30()
			self.iinits.setdefault(self.names[name], r.u30())
			traits()
		for _ in range(classes):
			r.u30()
			traits()
		for _ in range(r.u30()):
			r.u30()
			traits()
		# (start, end, method, max_stack, local_count, init_scope, max_scope, code_start, code_len)
		self.bodies = []
		for _ in range(r.u30()):
			start = r.pos
			header = [r.u30() for _ in range(5)]
			code_len = r.u30()
			code_start = r.pos
			r.skip(code_len)
			for _ in range(r.u30()):
				for _ in range(5):
					r.u30()
			traits()
			self.bodies.append((start, r.pos, *header, code_start, code_len))

	def mn(self, name):
		"""Encoded indices of the multinames called `name`."""
		return [u30_bytes(i) for i, n in enumerate(self.names) if n == name]

	def string(self, text):
		"""Encoded indices of the strings `text` (pushstring operands)."""
		return [u30_bytes(i) for i, n in enumerate(self.strings) if n == text]


def detour(code, appended, start, resume, new_code, dead_path=b""):
	"""Make code[start:resume] run new_code (appended), which jumps back to a label at resume - 1.

	new_code may also leave the method itself. dead_path is a valid path (same stack effect as
	new_code before its jump) kept after the branch; it is never taken."""
	target = len(code) + len(appended)
	block = bytearray(new_code)
	block += b"\x10" + s24_bytes((resume - 1) - (target + len(block) + 4))
	block += b"\x47"  # never reached: a branch cannot be the last instruction for Ruffle
	region = bytearray([0x26, 0x11]) + s24_bytes(target - (start + 5)) + dead_path
	size = resume - start
	if len(region) + 1 > size:
		raise ValueError("no room for the detour")
	region += b"\x02" * (size - 1 - len(region)) + b"\x09"
	code[start:resume] = region
	appended += block


def patch_plots(code, appended, abc):
	"""new Array(7, 8, 9, 12, 14, 17, 18, 19) -> every plot but the centre. Returns the count."""
	count = 0
	pos = 0
	while True:
		found = code.find(ORIGINAL_PLOTS, pos)
		if found < 0:
			return count
		pos = found + len(ORIGINAL_PLOTS)
		start = found - 2  # findpropstrict Array (0x5d, 1 byte multiname index)
		if start < 0 or code[start] != 0x5D or code[start + 1] & 0x80:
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
		new_code = bytes([0x5D, array_mn]) + NEW_PLOTS + bytes([0x4A, array_mn]) + u30_bytes(len(PLOTS)) + store_op
		zeros = min(8, (resume - start - 14) // 2)
		dead = bytes([0x5D, array_mn]) + b"\x24\x00" * zeros + bytes([0x4A, array_mn]) + u30_bytes(zeros) + store_op
		detour(code, appended, start, resume, new_code, dead)
		count += 1


def large_tiles(code, abc):
	"""Positions of the 25 pushbyte values of Base.arLargeTiles in code (junk jumps are skipped)."""
	stores = [b"\x56\x19\x61" + name for name in abc.mn("arLargeTiles")]
	start = code.find(b"\x24")
	while start >= 0:
		pos, values = start, []
		while len(values) < 25 and pos < len(code):
			if code[pos] == 0x24:
				values.append(pos + 1)
				pos += 2
			elif code[pos] == 0x10 and values:  # jump over junk bytes
				pos = pos + 4 + Reader(code, pos + 1).s24()
			else:
				break
		if len(values) == 25 and any(code.startswith(store, pos) for store in stores):
			return values
		start = code.find(b"\x24", start + 1)
	return None


def patch_large_tiles(code, abc):
	"""Base.arLargeTiles: the 16 negative numbers become positive. Returns the count."""
	values = large_tiles(code, abc)
	if not values or not any(code[v] >= 0x80 for v in values):
		return 0
	for v in values:
		if code[v] >= 0x80:
			code[v] = 256 - code[v]
	return 1


def find_name_chain(abc_bytes, abc, first, *names):
	"""Encoded `getlex first; getproperty names...` as found in abc_bytes, or None."""
	chains = [b"\x60" + m for m in abc.mn(first)]
	for name in names:
		chains = [c + b"\x66" + m for c in chains for m in abc.mn(name)]
	found = [c for c in chains if c in abc_bytes]
	return found[0] if len(found) == 1 else None


def assemble(parts):
	"""Bytes of a list of code parts: bytes, ("label", name) or (branch opcode, name).

	A ("label", name) part marks a position without emitting anything; ("here", name)
	marks it and emits the label instruction (needed where a backward branch lands)."""
	pos, labels = 0, {}
	for part in parts:
		if isinstance(part, tuple) and part[0] in ("label", "here"):
			labels[part[1]] = pos
			pos += part[0] == "here"
		else:
			pos += 4 if isinstance(part, tuple) else len(part)
	out = bytearray()
	for part in parts:
		if isinstance(part, tuple) and part[0] in ("label", "here"):
			if part[0] == "here":
				out += b"\x09"
		elif isinstance(part, tuple):
			out += bytes([part[0]]) + s24_bytes(labels[part[1]] - (len(out) + 4))
		else:
			out += part
	return bytes(out), labels


def callable_name(abc_bytes, abc, name, opcode, argc):
	"""Encoded multiname used as `opcode name argc` (callproperty, callpropvoid) in the code."""
	found = [m for m in abc.mn(name) if bytes([opcode]) + m + bytes([argc]) in abc_bytes]
	return found[0] if found else None


def patch_spawn_guard(code, appended, abc, local_count):
	"""SpawnSubcatFuncCluster(ids, tiles, count, ...): wild plots, nothing when none is free.

	Idle trolls and the Halloween pumpkin are given no plots (null): they go on the free plots
	of the outer ring (arBorderTiles still in Base.Main.availableGrid), as on the original
	island, then on any free plot once the whole ring is owned. With no free plot or a count
	of 0, nothing is spawned. Returns (patched count, locals added)."""
	abc_bytes = abc.abc
	grid = find_name_chain(abc_bytes, abc, "Base", "Main", "availableGrid")
	border = [b"\x60" + m for m in abc.mn("arBorderTiles") if b"\x60" + m in abc_bytes]
	index_of = callable_name(abc_bytes, abc, "indexOf", 0x46, 1)
	push = callable_name(abc_bytes, abc, "push", 0x4F, 1)
	if grid is None or len(border) != 1 or index_of is None or push is None:
		return 0, 0
	obj, idx, plot = (u30_bytes(local_count + i) for i in range(3))
	for array in abc.mn("Array"):
		for length in abc.mn("length"):
			# result = new Array(); if (count == 0) return result;
			create = b"\x5d" + array + b"\x4a" + array + b"\x00\x80" + array + b"\x63\x08"
			original = create + SPAWN_GUARD_ORIGINAL
			start = code.find(original)
			if start < 0 or code.find(original, start + 1) >= 0:
				continue
			resume = start + len(original)
			new_code, labels = assemble([
				create,
				b"\xd3\x24\x00", (0x13, "ret"),  # if (count == 0) return result
				b"\xd2\x20", (0x14, "check"),  # if (tiles == null) {
				create[:-2] + b"\xd6",  # tiles = new Array()
				border[0] + b"\x82\x63" + obj + b"\x24\x00\x63" + idx,  # for each (p in arBorderTiles)
				(0x10, "next"),
				("here", "body"),
				b"\x62" + obj + b"\x62" + idx + b"\x23\x90\x73\x63" + plot,  # plot = -p
				grid + b"\x62" + plot + b"\x46" + index_of + b"\x01\x24\x00", (0x15, "next"),  # if free
				b"\xd2\x62" + plot + b"\x4f" + push + b"\x01",  # tiles.push(plot)
				("label", "next"),
				b"\x32" + obj + idx, (0x11, "body"),
				b"\xd2\x66" + length + b"\x24\x00", (0x14, "check"),  # if (tiles.length == 0)
				grid + b"\x80" + array + b"\xd6",  # tiles = Base.Main.availableGrid }
				("label", "check"),
				b"\xd2\x66" + length + b"\x24\x00", (0x13, "ret"),  # if (tiles.length == 0) return result
				("label", "back"), b"\x10\x00\x00\x00", b"\x47",  # jump back (set below), then a returnvoid:
				# a branch cannot end the method
				("label", "ret"),
				b"\x62\x08\x48",  # return result
			])
			target = len(code) + len(appended)
			block = bytearray(new_code)
			back = labels["back"]
			block[back + 1:back + 4] = s24_bytes((resume - 1) - (target + back + 4))
			region = bytearray([0x26, 0x11]) + s24_bytes(target - (start + 5))
			region += b"\x02" * (resume - start - 1 - len(region)) + b"\x09"
			code[start:resume] = region
			appended += block
			return 1, 3
	return 0, 0


def adjacency_codes(abc):
	"""Base.clickOverPurchaseTile: `int(plot) - 1` and `int(plot) + 1` before their ifne, by name."""
	out = []
	for m in abc.mn("int"):
		head = b"\x5d" + m + b"\xd1\x46" + m + b"\x01"
		for tail, col in ((b"\x93", 1), (b"\x24\x01\xa0", 0)):
			if (head + tail + b"\x14") in abc.abc:
				out.append((head + tail, col))
	return out


def patch_adjacency(code, appended, abc):
	"""A plot is next to the owned plot on its left or right only on the same row.

	clickOverPurchaseTile compares each owned plot with plot - 1 and plot + 1: on the 5 x 5
	island, plot 5 (end of the first row) passed for the neighbour of plot 6 (start of the
	second). The value becomes -100 (no plot) when plot is on the first column (for plot - 1)
	or the last one (for plot + 1). Returns the count of places changed."""
	count = 0
	for value, col in adjacency_codes(abc):
		start = code.find(value + b"\x14")
		if start < 0:
			continue
		resume = start + len(value)
		block, labels = assemble([
			value,
			b"\xd1\x24\x05\xa4\x24" + bytes([col]), (0x14, "ok"),  # if (plot % 5 == col)
			b"\x29\x24\x9c",  # value = -100
			("label", "ok"),
			("label", "back"), b"\x10\x00\x00\x00", b"\x47",
		])
		target = len(code) + len(appended)
		block = bytearray(block)
		back = labels["back"]
		block[back + 1:back + 4] = s24_bytes((resume - 1) - (target + back + 4))
		# never taken: getlocal1 (the plot, an int) stands for the value
		region = bytearray([0x26, 0x11]) + s24_bytes(target - (start + 5)) + b"\xd1"
		region += b"\x02" * (resume - start - 1 - len(region)) + b"\x09"
		code[start:resume] = region
		appended += block
		count += 1
	return count


def same_size(abc_bytes, abc):
	"""Same-size replacements found by multiname: list of (old, new, expected count)."""
	out = [(BORDER, BORDER_OPEN, 1)]
	# spawnInit: MapInitializer.cleanBorderTiles() sold every building of the outer ring at each load
	for trace in abc.mn("Trace"):
		for init in abc.mn("MapInitializer"):
			for clean in abc.mn("cleanBorderTiles"):
				call = b"\x60" + init + b"\x4f" + clean + b"\x00"
				old = b"\x4f" + trace + b"\x01" + call
				if old in abc_bytes:
					out.append((old, b"\x4f" + trace + b"\x01" + b"\x02" * len(call), 1))
	for border in abc.mn("arBorderTiles"):
		for free in abc.mn("arAvailableAndBorderTiles"):
			if len(border) != len(free):
				continue
			getlex_border = b"\x60" + border
			if getlex_border not in abc_bytes:
				continue
			# resources and animals: for each (tile in arBorderTiles) -> for each (tile in null)
			out.append((getlex_border + b"\x82\x63\x07", b"\x20" + b"\x02" * len(border) + b"\x82\x63\x07", 2))
			# idle trolls and the pumpkin: SpawnSubcatFuncCluster(ids, null, ...), see patch_spawn_guard
			nothing = b"\x20" + b"\x02" * len(border)
			out.append((getlex_border + b"\xd2\x62\x05", nothing + b"\xd2\x62\x05", 1))
			out.append((b"\x56\x01" + getlex_border + b"\x24\x01", b"\x56\x01" + nothing + b"\x24\x01", 1))
	return out


def patch_abc(abc_bytes):
	abc = Abc(abc_bytes)
	out = bytearray()
	last = 0
	done = {"plots": 0, "large_tiles": 0, "spawn_guard": 0, "adjacency": 0}
	for start, end, method, max_stack, local_count, init_scope, max_scope, code_start, code_len in abc.bodies:
		code = bytearray(abc_bytes[code_start:code_start + code_len])
		appended = bytearray()
		changed = 0
		extra_locals = 0
		if ORIGINAL_PLOTS in code:
			n = patch_plots(code, appended, abc)
			done["plots"] += n
			changed += n
		if b"\x56\x19\x61" in code:
			n = patch_large_tiles(code, abc)
			done["large_tiles"] += n
			changed += n
		if any(value + b"\x14" in code for value, col in adjacency_codes(abc)):
			n = patch_adjacency(code, appended, abc)
			done["adjacency"] += n
			changed += n
		if SPAWN_GUARD_ORIGINAL in code:
			n, extra_locals = patch_spawn_guard(code, appended, abc, local_count)
			done["spawn_guard"] += n
			changed += n
		if not changed:
			continue
		new_code = bytes(code + appended)
		out += abc_bytes[last:start]
		out += u30_bytes(method) + u30_bytes(max_stack + len(PLOTS)) + u30_bytes(local_count + extra_locals)
		out += u30_bytes(init_scope) + u30_bytes(max_scope) + u30_bytes(len(new_code)) + new_code
		out += abc_bytes[code_start + code_len:end]
		last = end
	out += abc_bytes[last:]
	for old, new, expected in same_size(abc_bytes, abc):
		found = out.count(old)
		if found == expected:
			out = out.replace(old, new)
		done[old.hex()] = found if found == expected else -found
	return bytes(out), done


def read_swf(path):
	data = open(path, "rb").read()
	if data[:3] == b"CWS":
		return data[3], zlib.decompress(data[8:])
	if data[:3] == b"FWS":
		return data[3], data[8:]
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


def abc_offset(body, start, code):
	if code == 72:
		return start
	pos = start + 4
	while body[pos] != 0:
		pos += 1
	return pos + 1


def patch_swf(body, patch=None):
	"""Rewrite the first ABC block of a SWF body with patch(abc) -> (new abc, report)."""
	patch = patch or patch_abc
	out = bytearray()
	report = None
	for code, tag_start, start, end in tags(body):
		if code is None:
			out += body[:end]
			continue
		if code in (72, 82) and report is None:
			off = abc_offset(body, start, code)
			new_abc, report = patch(body[off:end])
			payload = body[start:off] + new_abc
			out += struct.pack("<HI", (code << 6) | 0x3F, len(payload)) + payload
			continue
		out += body[tag_start:end]
	return bytes(out), report


EXPECTED = {"plots": 2, "large_tiles": 1, "spawn_guard": 1, "adjacency": 2}


def is_complete(report):
	return report is not None and all(report.get(k) == v for k, v in EXPECTED.items()) \
		and all(v > 0 for k, v in report.items() if k not in EXPECTED) and len(report) == len(EXPECTED) + 5


def state(abc_bytes):
	"""What is left to patch in an ABC block: name -> True when that part is done."""
	abc = Abc(abc_bytes)
	tiles = None
	for start, end, *header, code_start, code_len in abc.bodies:
		tiles = tiles or large_tiles(abc_bytes[code_start:code_start + code_len], abc)
		if tiles:
			tiles = [abc_bytes[code_start + v] for v in tiles]
			break
	spawn = [old for old, new, expected in same_size(abc_bytes, abc)[1:]]
	return {
		"plots": abc_bytes.count(NEW_PLOTS) == 2 and ORIGINAL_PLOTS not in abc_bytes,
		"border": abc_bytes.count(BORDER_OPEN) == 1 and BORDER not in abc_bytes,
		"large_tiles": bool(tiles) and all(v < 0x80 for v in tiles),
		"spawn": not any(old in abc_bytes for old in spawn),
		"spawn_guard": SPAWN_GUARD_ORIGINAL not in abc_bytes,
		"adjacency": not adjacency_codes(abc),
	}


def check(body):
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			return state(body[abc_offset(body, start, code):end])
	return {}


def main(argv):
	if len(argv) >= 2 and argv[0] == "--check":
		_, body = read_swf(argv[1])
		parts = check(body)
		ok = bool(parts) and all(parts.values())
		todo = ", ".join(k for k, v in parts.items() if not v)
		print(f"{argv[1]}: " + ("patched" if ok else f"NOT patched ({todo})"))
		return 0 if ok else 1
	if not argv:
		print(__doc__)
		return 2
	src = argv[0]
	dst = argv[1] if len(argv) > 1 else src
	version, body = read_swf(src)
	parts = check(body)
	if parts and all(parts.values()):
		print(f"{src}: already patched")
		return 0
	new_body, report = patch_swf(body)
	if not is_complete(report):
		print(f"{src}: not every place was found, not written: {report}")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: the Frontier is open ({len(PLOTS) + 1} plots)")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
