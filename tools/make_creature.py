"""Make the graphics of a new creature from the sprite of an existing one, with new colours.

The sprite of a unit (assets/buildingsprites/<img_name>.swf) is made of bitmaps (the parts of
the body: DefineBitsJPEG3, JPEG with an alpha channel, and DefineBitsLossless2, ARGB) put
together by shapes and sprites, plus a few vector shapes (glows, shadows). This tool writes a
copy of the sprite where every colour goes through the same change, in HSV:

    hue + `hue` degrees, saturation x `sat`, value x `val`

Pixels with almost no colour (white smoke, black outlines, grey) keep their hue (it has no
meaning for them) but get the value change. Vector colours (solid fills, gradients and lines
of DefineShape 1-4 and DefineMorphShape) get the same change. The sprite keeps its symbol
class: the game finds the animation of a unit by the class name inside the file, which is the
the img_name of the unit, and every sprite is loaded in the same application domain: the
copy gets new class names (every string of its ABC block and of its SymbolClass tag holding
the old img_name gets the new one).

The thumbnail (assets/buildingthumbs/<img_name>.jpg) gets the same change (pixels close to
the white background are kept).

With --colorize HUE SAT, every pixel gets the hue HUE (grey creatures: stone, steel, white
fur), with a saturation of at least SAT for the mid tones. With --range FROM TO, only the
hues from FROM to TO degrees turn (the other colours keep their hue).

With --scale S, the creature is S times bigger (the placements of its main symbol: a boss).

Usage: python tools/make_creature.py <img_name> <new_img_name> <hue> <sat> <val> [--colorize HUE SAT] [--range FROM TO] [--scale S] [--assets DIR]
"""
import argparse
import io
import os
import struct
import sys
import zlib

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch_client_lands import Reader, read_swf, tags, u30_bytes  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------- colours

def _rgb_to_hsv(rgb):
	rgb = rgb.astype(np.float32) / 255.0
	r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
	mx = rgb.max(-1)
	mn = rgb.min(-1)
	d = mx - mn
	h = np.zeros_like(mx)
	nz = d > 1e-6
	rm = nz & (mx == r)
	gm = nz & (mx == g) & ~rm
	bm = nz & ~rm & ~gm
	h[rm] = ((g - b)[rm] / d[rm]) % 6
	h[gm] = (b - r)[gm] / d[gm] + 2
	h[bm] = (r - g)[bm] / d[bm] + 4
	h = h / 6.0
	s = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0)
	return h, s, mx


def _hsv_to_rgb(h, s, v):
	i = np.floor(h * 6).astype(np.int32) % 6
	f = h * 6 - np.floor(h * 6)
	p = v * (1 - s)
	q = v * (1 - f * s)
	t = v * (1 - (1 - f) * s)
	r = np.choose(i, [v, q, p, p, t, v])
	g = np.choose(i, [t, v, v, q, p, p])
	b = np.choose(i, [p, p, t, v, v, q])
	return np.clip(np.stack([r, g, b], -1) * 255 + 0.5, 0, 255).astype(np.uint8)


class Recolor:
	def __init__(self, hue, sat, val, colorize=None, hue_range=None):
		self.hue, self.sat, self.val = hue / 360.0, sat, val
		self.colorize = colorize  # (hue in degrees, saturation): every pixel gets this hue
		self.hue_range = hue_range  # (from, to) in degrees: only these hues turn

	def array(self, rgb):
		"""rgb: uint8 array (..., 3) -> recoloured array."""
		h, s, v = _rgb_to_hsv(rgb)
		if self.colorize:
			hue, sat = self.colorize
			h = np.full_like(h, (hue / 360.0) % 1.0)
			# stone and steel get the colour; black outlines and white light stay as they are
			s = np.clip(np.maximum(s * self.sat, sat * np.clip(v * 1.6, 0, 1) * np.clip((1 - v) * 4, 0, 1) + s * 0.3), 0, 1)
			v = np.clip(v * self.val, 0, 1)
			return _hsv_to_rgb(h, s, v)
		# grey pixels: no hue to turn, keep their (low) saturation
		coloured = np.clip((s - 0.08) / 0.12, 0, 1)
		if self.hue_range:
			lo, hi = (x / 360.0 for x in self.hue_range)
			inside = ((h - lo) % 1.0) <= ((hi - lo) % 1.0)
			# soft edges of 10 degrees
			dist = np.minimum((lo - h) % 1.0, (h - hi) % 1.0)
			coloured = coloured * np.where(inside, 1.0, np.clip(1 - dist * 36, 0, 1))
		h = (h + self.hue * coloured) % 1.0
		s = np.clip(s * (1 + (self.sat - 1) * coloured), 0, 1)
		v = np.clip(v * self.val, 0, 1)
		return _hsv_to_rgb(h, s, v)

	def color(self, r, g, b):
		out = self.array(np.array([[[r, g, b]]], dtype=np.uint8))[0, 0]
		return int(out[0]), int(out[1]), int(out[2])

	def image(self, im):
		"""PIL RGB or RGBA image (straight alpha)."""
		a = np.asarray(im.convert("RGBA")).copy()
		a[..., :3] = self.array(a[..., :3])
		return Image.fromarray(a, "RGBA") if im.mode == "RGBA" else Image.fromarray(a[..., :3], "RGB")


# ---------------------------------------------------------------- bitmaps

def _jpeg_bytes(im, quality=92):
	buf = io.BytesIO()
	im.save(buf, "JPEG", quality=quality, subsampling=0)
	return buf.getvalue()


def recolor_jpeg3(payload, rc):
	cid, off = struct.unpack_from("<HI", payload, 0)
	jpg = payload[6:6 + off]
	alpha = payload[6 + off:]
	im = Image.open(io.BytesIO(jpg)).convert("RGB")
	data = _jpeg_bytes(rc.image(im))
	return struct.pack("<HI", cid, len(data)) + data + alpha


def recolor_jpeg2(payload, rc):
	cid = payload[:2]
	jpg = payload[2:]
	if jpg[:4] == b"\xff\xd9\xff\xd8":  # old encoders put an empty block first
		jpg = jpg[4:]
	im = Image.open(io.BytesIO(jpg)).convert("RGB")
	return cid + _jpeg_bytes(rc.image(im))


def recolor_lossless2(payload, rc):
	cid, fmt, w, h = struct.unpack_from("<HBHH", payload, 0)
	if fmt == 5:
		raw = np.frombuffer(zlib.decompress(payload[7:]), dtype=np.uint8)[:w * h * 4].reshape(h, w, 4).copy()
		a = raw[..., 0:1].astype(np.float32)
		# premultiplied ARGB: back to straight colours, recolour, multiply again
		rgb = np.where(a > 0, raw[..., 1:4] * 255.0 / np.maximum(a, 1), 0)
		rgb = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
		rgb = rc.array(rgb).astype(np.float32) * a / 255.0
		raw[..., 1:4] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
		return payload[:7] + zlib.compress(raw.tobytes(), 9)
	if fmt == 3:
		size = payload[7] + 1
		data = bytearray(zlib.decompress(payload[8:]))
		for i in range(size):  # colour table of RGBA entries
			r, g, b = data[i * 4:i * 4 + 3]
			data[i * 4:i * 4 + 3] = bytes(rc.color(r, g, b))
		return payload[:8] + zlib.compress(bytes(data), 9)
	return payload


# ---------------------------------------------------------------- shapes

class Bits:
	def __init__(self, data, pos):
		self.data, self.pos, self.bit = data, pos, 0

	def align(self):
		if self.bit:
			self.pos += 1
			self.bit = 0

	def ub(self, n):
		v = 0
		for _ in range(n):
			v = (v << 1) | ((self.data[self.pos] >> (7 - self.bit)) & 1)
			self.bit += 1
			if self.bit == 8:
				self.bit = 0
				self.pos += 1
		return v

	def u8(self):
		self.align()
		v = self.data[self.pos]
		self.pos += 1
		return v

	def u16(self):
		self.align()
		v = struct.unpack_from("<H", self.data, self.pos)[0]
		self.pos += 2
		return v

	def rect(self):
		self.align()
		n = self.ub(5)
		self.ub(4 * n)
		self.align()

	def matrix(self):
		self.align()
		if self.ub(1):
			self.ub(self.ub(5) * 2)
		if self.ub(1):
			self.ub(self.ub(5) * 2)
		self.ub(self.ub(5) * 2)
		self.align()


class ShapeColors:
	"""Finds the offsets of every colour of a shape tag (payload) and recolours them in place."""

	def __init__(self, data, version):
		self.data = data
		self.version = version  # 1..4
		self.colors = []  # offsets of RGB(A) colours

	def color(self, b):
		b.align()
		self.colors.append(b.pos)
		b.pos += 4 if self.version >= 3 else 3

	def gradient(self, b, focal):
		b.align()
		n = b.u8() & 0x0F
		for _ in range(n):
			b.u8()
			self.color(b)
		if focal:
			b.u16()

	def fill_styles(self, b):
		n = b.u8()
		if n == 0xFF:
			n = b.u16()
		for _ in range(n):
			kind = b.u8()
			if kind == 0x00:
				self.color(b)
			elif kind in (0x10, 0x12, 0x13):
				b.matrix()
				self.gradient(b, kind == 0x13)
			elif kind in (0x40, 0x41, 0x42, 0x43):
				b.u16()
				b.matrix()
			else:
				raise ValueError(f"fill style {kind:#x}")

	def line_styles(self, b):
		n = b.u8()
		if n == 0xFF:
			n = b.u16()
		for _ in range(n):
			b.u16()
			if self.version == 4:
				b.align()
				b.ub(2)  # start cap
				join = b.ub(2)
				has_fill = b.ub(1)
				b.ub(11)
				if join == 2:
					b.u16()
				if has_fill:
					self.fill_styles_one(b)
				else:
					self.color(b)
			else:
				self.color(b)

	def fill_styles_one(self, b):
		kind = b.u8()
		if kind == 0x00:
			self.color(b)
		elif kind in (0x10, 0x12, 0x13):
			b.matrix()
			self.gradient(b, kind == 0x13)
		elif kind in (0x40, 0x41, 0x42, 0x43):
			b.u16()
			b.matrix()

	def parse(self):
		b = Bits(self.data, 2)
		b.rect()
		if self.version == 4:
			b.rect()
			b.u8()
		self.fill_styles(b)
		self.line_styles(b)
		b.align()
		fill_bits, line_bits = b.ub(4), b.ub(4)
		while True:
			if b.ub(1) == 0:
				flags = b.ub(5)
				if flags == 0:
					break
				if flags & 0x01:
					b.ub(b.ub(5) * 2)
				if flags & 0x02:
					b.ub(fill_bits)
				if flags & 0x04:
					b.ub(fill_bits)
				if flags & 0x08:
					b.ub(line_bits)
				if flags & 0x10:
					self.fill_styles(b)
					self.line_styles(b)
					b.align()
					fill_bits, line_bits = b.ub(4), b.ub(4)
			else:
				straight = b.ub(1)
				n = b.ub(4) + 2
				if straight:
					if b.ub(1):
						b.ub(2 * n)
					else:
						b.ub(1)
						b.ub(n)
				else:
					b.ub(4 * n)
		return self

	def parse_morph(self, version):
		b = Bits(self.data, 2)
		b.rect()
		b.rect()
		if version == 2:
			b.rect()
			b.rect()
			b.u8()
		b.align()
		b.pos += 4  # offset to the end edges
		self.version = 3  # RGBA colours
		n = b.u8()
		if n == 0xFF:
			n = b.u16()
		for _ in range(n):
			kind = b.u8()
			if kind == 0x00:
				self.color(b)
				self.color(b)
			elif kind in (0x10, 0x12, 0x13):
				b.matrix()
				b.matrix()
				b.align()
				for _ in range(b.u8() & 0x0F):
					b.u8(); self.color(b)
					b.u8(); self.color(b)
			elif kind in (0x40, 0x41, 0x42, 0x43):
				b.u16()
				b.matrix()
				b.matrix()
			else:
				raise ValueError(f"morph fill style {kind:#x}")
		n = b.u8()
		if n == 0xFF:
			n = b.u16()
		for _ in range(n):
			b.u16(); b.u16()
			if version == 2:
				b.align()
				b.ub(2)
				join = b.ub(2)
				has_fill = b.ub(1)
				b.ub(11)
				if join == 2:
					b.u16()
				if has_fill:
					raise ValueError("morph line fill")
			self.color(b)
			self.color(b)
		return self

	def apply(self, rc):
		out = bytearray(self.data)
		for pos in self.colors:
			out[pos:pos + 3] = bytes(rc.color(*out[pos:pos + 3]))
		return bytes(out)


SHAPES = {2: 1, 22: 2, 32: 3, 83: 4}


# ---------------------------------------------------------------- class names

def rename_abc(abc, old, new):
	"""The ABC block with `old` replaced by `new` in every string of its pool."""
	r = Reader(abc, 4)
	for _ in range(2):
		for _ in range(max(0, r.u30() - 1)):
			r.u30()
	r.skip(8 * max(0, r.u30() - 1))
	start = r.pos
	count = r.u30()
	pool = bytearray(u30_bytes(count))
	for _ in range(max(0, count - 1)):
		n = r.u30()
		text = abc[r.pos:r.pos + n].replace(old.encode(), new.encode())
		r.skip(n)
		pool += u30_bytes(len(text)) + text
	return abc[:start] + bytes(pool) + abc[r.pos:]


def rename_symbols(payload, old, new):
	count = struct.unpack_from("<H", payload, 0)[0]
	pos, out = 2, bytearray(payload[:2])
	for _ in range(count):
		end = payload.index(b"\0", pos + 2)
		out += payload[pos:pos + 2] + payload[pos + 2:end].replace(old.encode(), new.encode()) + b"\0"
		pos = end + 1
	return bytes(out)


# ---------------------------------------------------------------- size

class BitWriter:
	def __init__(self):
		self.bits = []

	def ub(self, v, n):
		self.bits += [(v >> (n - 1 - i)) & 1 for i in range(n)]

	def sb(self, v, n):
		self.ub(v & ((1 << n) - 1), n)

	def bytes(self):
		b = self.bits + [0] * (-len(self.bits) % 8)
		return bytes(int("".join(map(str, b[i:i + 8])), 2) for i in range(0, len(b), 8))


def _sbits(r, n):
	v = r.ub(n)
	return v - (1 << n) if n and v >> (n - 1) else v


def read_matrix(data, pos):
	"""((scale x, scale y, rotate 0, rotate 1) as 16.16, (translate x, y) in twips, end)."""
	r = Bits(data, pos)
	sx = sy = 1 << 16
	r0 = r1 = 0
	if r.ub(1):
		n = r.ub(5)
		sx, sy = _sbits(r, n), _sbits(r, n)
	if r.ub(1):
		n = r.ub(5)
		r0, r1 = _sbits(r, n), _sbits(r, n)
	n = r.ub(5)
	tx, ty = _sbits(r, n), _sbits(r, n)
	r.align()
	return (sx, sy, r0, r1), (tx, ty), r.pos


def write_matrix(m, t):
	sx, sy, r0, r1 = m
	w = BitWriter()
	n = max(abs(v).bit_length() + 1 for v in (sx, sy))
	w.ub(1, 1); w.ub(n, 5); w.sb(sx, n); w.sb(sy, n)
	if r0 or r1:
		n = max(abs(v).bit_length() + 1 for v in (r0, r1))
		w.ub(1, 1); w.ub(n, 5); w.sb(r0, n); w.sb(r1, n)
	else:
		w.ub(0, 1)
	n = max(max(abs(v).bit_length() + 1 for v in t), 1)
	w.ub(n, 5); w.sb(t[0], n); w.sb(t[1], n)
	return w.bytes()


def scale_sprite(payload, factor):
	"""DefineSprite: every PlaceObject2 of its timeline gets a matrix `factor` times bigger
	(the main symbol of a unit places the animation of each direction: the whole unit grows,
	around its origin, its feet)."""
	out = bytearray(payload[:4])
	pos = 4
	while pos < len(payload):
		h = struct.unpack_from("<H", payload, pos)[0]
		code, ln = h >> 6, h & 0x3F
		hl = 2
		if ln == 0x3F:
			ln = struct.unpack_from("<I", payload, pos + 2)[0]
			hl = 6
		tag = payload[pos + hl:pos + hl + ln]
		pos += hl + ln
		if code == 26 and tag[0] & 0x04:
			head = 3 + (2 if tag[0] & 0x02 else 0)
			m, t, end = read_matrix(tag, head)
			m = tuple(int(round(v * factor)) for v in m)
			t = tuple(int(round(v * factor)) for v in t)
			tag = tag[:head] + write_matrix(m, t) + tag[end:]
		elif code == 70 and tag[0] & 0x04:
			raise ValueError("PlaceObject3 with a matrix: not supported")
		out += struct.pack("<HI", (code << 6) | 0x3F, len(tag)) + tag
	return bytes(out)


def main_symbol(body, name):
	"""Character id of the symbol of class `name` (SymbolClass)."""
	for code, _, start, end in tags(body):
		if code == 76:
			payload = body[start:end]
			pos = 2
			for _ in range(struct.unpack_from("<H", payload, 0)[0]):
				cid = struct.unpack_from("<H", payload, pos)[0]
				stop = payload.index(b"\0", pos + 2)
				if payload[pos + 2:stop] == name.encode():
					return cid
				pos = stop + 1
	return None


def recolor_swf(body, rc, old=None, new_name=None, scale=1.0):
	out = bytearray()
	counts = {}
	main_id = main_symbol(body, old) if scale != 1.0 else None
	for code, tag_start, start, end in tags(body):
		if code is None:
			out += body[:end]
			continue
		payload = body[start:end]
		new = None
		try:
			if code == 39 and main_id is not None and struct.unpack_from("<H", payload, 0)[0] == main_id:
				new = scale_sprite(payload, scale)
			elif code == 82 and old:
				end_name = payload.index(b"\0", 4) + 1
				new = payload[:4] + payload[4:end_name].replace(old.encode(), new_name.encode()) + rename_abc(payload[end_name:], old, new_name)
			elif code == 72 and old:
				new = rename_abc(payload, old, new_name)
			elif code == 76 and old:
				new = rename_symbols(payload, old, new_name)
			elif code == 35:
				new = recolor_jpeg3(payload, rc)
			elif code == 21:
				new = recolor_jpeg2(payload, rc)
			elif code == 36:
				new = recolor_lossless2(payload, rc)
			elif code in SHAPES:
				new = ShapeColors(payload, SHAPES[code]).parse().apply(rc)
			elif code in (46, 84):
				new = ShapeColors(payload, 3).parse_morph(1 if code == 46 else 2).apply(rc)
		except (ValueError, IndexError, OSError, zlib.error) as e:
			print(f"  tag {code} kept: {e}")
			new = None
		if new is None:
			out += body[tag_start:end]
			continue
		counts[code] = counts.get(code, 0) + 1
		out += struct.pack("<HI", (code << 6) | 0x3F, len(new)) + new
	return bytes(out), counts


def recolor_thumb(src, dst, rc):
	im = Image.open(src).convert("RGB")
	a = np.asarray(im).copy()
	new = rc.array(a)
	# keep the light background of the thumbnails
	light = (a.min(-1) > 225)[..., None]
	Image.fromarray(np.where(light, a, new).astype(np.uint8), "RGB").save(dst, "JPEG", quality=92)


def make(img, new_img, hue, sat, val, assets=None, colorize=None, hue_range=None, scale=1.0):
	assets = assets or os.path.join(ROOT, "assets")
	rc = Recolor(hue, sat, val, colorize, hue_range)
	version, body = read_swf(os.path.join(assets, "buildingsprites", f"{img}.swf"))
	new_body, counts = recolor_swf(body, rc, img, new_img, scale)
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(os.path.join(assets, "buildingsprites", f"{new_img}.swf"), "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	thumb = os.path.join(assets, "buildingthumbs", f"{img}.jpg")
	if os.path.isfile(thumb) and os.path.getsize(thumb) > 0:
		recolor_thumb(thumb, os.path.join(assets, "buildingthumbs", f"{new_img}.jpg"), rc)
	return counts


def main(argv):
	p = argparse.ArgumentParser(description="New creature graphics from an existing sprite")
	p.add_argument("img")
	p.add_argument("new_img")
	p.add_argument("hue", type=float)
	p.add_argument("sat", type=float)
	p.add_argument("val", type=float)
	p.add_argument("--assets")
	p.add_argument("--colorize", nargs=2, type=float, metavar=("HUE", "SAT"),
		help="give every pixel this hue (for grey creatures: stone, steel); hue is then ignored")
	p.add_argument("--range", nargs=2, type=float, metavar=("FROM", "TO"),
		help="turn only the hues from FROM to TO degrees (e.g. 170 260: the blues)")
	p.add_argument("--scale", type=float, default=1.0,
		help="size of the new creature (2: twice as big; for a boss)")
	a = p.parse_args(argv)
	counts = make(a.img, a.new_img, a.hue, a.sat, a.val, a.assets, a.colorize, a.range, a.scale)
	print(f"{a.new_img}: recoloured tags {counts}")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
