"""New pictures for the ground of the islands: a real coast instead of a flat ground cut by the sea.

The ground of a quest is 5 x 5 big tiles, frames of a ground sprite (terrenodesierto.swf,
terrenohielo.swf, terrenoselva.swf, terrenomineral.swf; see tools/patch_client_shores.py):

- the inside (frame 3) is one bitmap, the same in the 25 tiles: a flat colour with a light grain;
- a shore (frames 6-9) is the inside with a strip on top: one bitmap, mirrored for each side of
  the diamond, a thin beach and a band of the blue of the sea (Config.BG_COLOR_BLUE) along a
  straight border;
- a corner (frames 10-13) is two strips and a patch for the point of the island.

This tool keeps the shapes of the sprite and draws its bitmaps again:

- the strip: a coast that winds (bays and capes, the same at both ends of the strip so that the
  tiles of a side join), shallow water from turquoise to the deep blue of the sea at the border
  of the tile, waves, foam, wet then dry beach that fades into the inside. Each pixel of the
  strip is computed from its place in the tile (the placement of the strip in the shape of the
  right shore);
- the patches of the corners: the two coasts of the corner, from the placements of the patch
  and of the strips in the shape of the corner;
- the inside: the original texture with patches of light and shade, ripples (sand), clumps
  (grass), cracks (rock): seamless noise, periodic on the tile.

The coast stays in the 6 cells of the tile closest to the sea (a big tile is 20 cells): the
maps of the islands keep their buildings at 9 cells or more from the border.

Usage: python tools/make_shores.py <ground> <original.swf> <out.swf> [--seed N]
  ground: desert, ice, jungle or mineral (colours of the beach and of the inside), or home: the
  land of the empire (terreno.swf), a meadow (only the inside: it has no shore)
  original.swf: the sprite as the game had it (e.g. git show <rev>:assets/buildingsprites/terrenodesierto.swf)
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
from patch_client_lands import read_swf, tags  # noqa: E402
from preview_island import frames  # noqa: E402

TILE_W, TILE_H = 2160, 1080
SEA = np.array([46, 148, 230], np.float32)  # Config.BG_COLOR_BLUE: the sea around the map

# colours (RGB) of each ground
GROUNDS = {
	"desert": {"beach": (246, 224, 160), "wet": (196, 160, 98), "shallow": (112, 214, 222), "foam": (255, 255, 246),
		"inside": "sand"},
	"jungle": {"beach": (238, 216, 154), "wet": (186, 156, 100), "shallow": (100, 206, 214), "foam": (250, 255, 250),
		"inside": "grass"},
	"ice": {"beach": (214, 236, 248), "wet": (168, 210, 236), "shallow": (130, 214, 238), "foam": (255, 255, 255),
		"inside": "snow"},
	"mineral": {"beach": (128, 82, 58), "wet": (86, 56, 44), "shallow": (96, 186, 214), "foam": (236, 244, 246),
		"inside": "rock"},
	# the land of the empire (terreno.swf: no shore, only the inside; the land not bought yet is the
	# same picture, darker)
	"home": {"inside": "meadow"},
}


# ---------------------------------------------------------------- SWF

class Bits:
	def __init__(self, data, pos=0):
		self.d, self.p = data, pos * 8

	def ub(self, n):
		v = 0
		for _ in range(n):
			v = (v << 1) | ((self.d[self.p >> 3] >> (7 - (self.p & 7))) & 1)
			self.p += 1
		return v

	def sb(self, n):
		v = self.ub(n)
		return v - (1 << n) if n and v & (1 << (n - 1)) else v

	def align(self):
		self.p = (self.p + 7) & ~7

	def u8(self):
		self.align()
		v = self.d[self.p >> 3]
		self.p += 8
		return v

	def u16(self):
		self.align()
		v = struct.unpack_from("<H", self.d, self.p >> 3)[0]
		self.p += 16
		return v


def _matrix(bt):
	"""(a, d, tx, ty) in pixels: bitmap pixel (x, y) -> (a x + tx, d y + ty) (no rotation in the grounds)."""
	bt.align()
	a = d = 1.0
	if bt.ub(1):
		n = bt.ub(5)
		a, d = bt.sb(n) / 65536 / 20, bt.sb(n) / 65536 / 20
	rotated = False
	if bt.ub(1):
		n = bt.ub(5)
		r0, r1 = bt.sb(n), bt.sb(n)
		rotated = bool(r0 or r1)
	n = bt.ub(5)
	tx, ty = bt.sb(n) / 20, bt.sb(n) / 20
	return (a, d, tx, ty) if not rotated else None


def _fills(bt, code):
	n = bt.u8()
	if n == 0xFF and code >= 22:
		n = bt.u16()
	out = []
	for _ in range(n):
		kind = bt.u8()
		if kind == 0:
			bt.p += 8 * (4 if code == 32 else 3)
		elif kind in (0x10, 0x12, 0x13):
			_matrix(bt)
			count = bt.u8()  # (bt.p += f(bt) would lose the bits read by f)
			bt.p += 8 * count * (5 if code == 32 else 4)
		elif kind in (0x40, 0x41, 0x42, 0x43):
			bid = bt.u16()
			out.append((bid, _matrix(bt)))
		else:
			raise ValueError(f"fill style {kind:#x}")
	return out


def _lines(bt, code):
	n = bt.u8()
	if n == 0xFF:
		n = bt.u16()
	bt.p += 8 * n * (2 + (4 if code == 32 else 3))


def bitmap_fills(payload, code):
	"""[(bitmap id, (a, d, tx, ty))] of a DefineShape."""
	bt = Bits(payload, 2)
	n = bt.ub(5)
	bt.p += 4 * n
	fills = _fills(bt, code)
	_lines(bt, code)
	bt.align()
	nf, nl = bt.ub(4), bt.ub(4)
	while True:
		if bt.ub(1) == 0:
			flags = bt.ub(5)
			if flags == 0:
				break
			if flags & 1:
				n = bt.ub(5)
				bt.p += 2 * n
			bt.p += nf * ((flags >> 1) & 1) + nf * ((flags >> 2) & 1) + nl * ((flags >> 3) & 1)
			if flags & 16:
				fills += _fills(bt, code)
				_lines(bt, code)
				bt.align()
				nf, nl = bt.ub(4), bt.ub(4)
		elif bt.ub(1):
			n = bt.ub(4) + 2
			general = bt.ub(1)
			bt.p += 2 * n if general else 1 + n
		else:
			n = bt.ub(4) + 2
			bt.p += 4 * n
	return [f for f in fills if f[0] != 0xFFFF and f[1]]


def read_bitmap(payload, code):
	if code == 35:
		n = struct.unpack_from("<I", payload, 2)[0]
		im = Image.open(io.BytesIO(payload[6:6 + n])).convert("RGBA")
		alpha = np.frombuffer(zlib.decompress(payload[6 + n:]), np.uint8).reshape(im.size[1], im.size[0])
		im.putalpha(Image.fromarray(alpha))
		return im
	raise ValueError(f"bitmap tag {code}")


def bitmap_payload(cid, rgba, quality=88):
	"""DefineBitsJPEG3: the colours in JPEG, the alpha in zlib. Flash wants the colours premultiplied
	by the alpha? No: JPEG3 colours are not premultiplied."""
	rgba = np.clip(rgba, 0, 255).astype(np.uint8)
	buf = io.BytesIO()
	Image.fromarray(rgba[..., :3], "RGB").save(buf, "JPEG", quality=quality, subsampling=0)
	jpeg = buf.getvalue()
	return struct.pack("<HI", cid, len(jpeg)) + jpeg + zlib.compress(rgba[..., 3].tobytes(), 9)


# ---------------------------------------------------------------- noise

def periodic_noise(size, power, rng):
	"""A field on a torus (size x size), mean 0, std 1: random spectrum ~ 1/f^power."""
	fx = np.fft.fftfreq(size)[:, None]
	fy = np.fft.rfftfreq(size)[None, :]
	f = np.sqrt(fx ** 2 + fy ** 2)
	f[0, 0] = 1
	spectrum = (rng.normal(size=f.shape) + 1j * rng.normal(size=f.shape)) / f ** power
	spectrum[0, 0] = 0
	field = np.fft.irfft2(spectrum, s=(size, size))
	return (field - field.mean()) / field.std()


def sample(field, u, v):
	"""Bilinear sample of a periodic field at (u, v) in tile units (period 1)."""
	n = field.shape[0]
	x, y = (u % 1) * n, (v % 1) * n
	x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
	fx, fy = x - x0, y - y0
	x1, y1 = (x0 + 1) % n, (y0 + 1) % n
	x0, y0 = x0 % n, y0 % n
	return (field[x0, y0] * (1 - fx) * (1 - fy) + field[x1, y0] * fx * (1 - fy)
		+ field[x0, y1] * (1 - fx) * fy + field[x1, y1] * fx * fy)


def smooth(x, a, b):
	t = np.clip((x - a) / (b - a), 0, 1)
	return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- the coast

class Coast:
	"""The coast of the right shore of a tile (from the right point (2160, 540) to the bottom point
	(1080, 1080)), in tile pixels: d = height above the border (vertical), t = place along the
	side (0 at the right point, 1 at the bottom point)."""

	def __init__(self, rng):
		self.phase = rng.uniform(0, 2 * np.pi, 8)
		self.amp = np.array([1.0, 0.6, 0.3, 0.14, 0.08, 0.05, 0.035, 0.025])
		self.grain = periodic_noise(512, 1.2, rng)
		self.foam = periodic_noise(256, 0.9, rng)

	def depth(self, t):
		"""Height of the coast above the border: 70 to 170 pixels (2.5 to 6 cells), periodic in t."""
		k = np.arange(1, 9)[:, None]
		wave = (self.amp[:, None] * np.sin(2 * np.pi * k * np.asarray(t)[None, :] + self.phase[:, None])).sum(0)
		return 120 + 50 * wave / self.amp.sum() * 1.6

	@staticmethod
	def place(x, y):
		t = (2160 - x) / 1080.0
		d = 540 + (2160 - x) * 0.5 - y
		return t, d


def shore_pixels(coast, colours, x, y, extra=None):
	"""RGBA of the shore at tile pixels (x, y): the right shore, or (extra) the nearest of
	several shores given as [(t, d), ...]."""
	t, d = coast.place(x, y)
	c = coast.depth(t.ravel()).reshape(t.shape)
	e = d - c  # < 0: in the sea
	if extra:
		for t2, d2 in extra:
			c2 = coast.depth(t2.ravel()).reshape(t2.shape)
			e2 = d2 - c2
			nearer = e2 < e
			# soft minimum: the point of the island is rounded (sharper away from the point)
			k = 34.0
			soft = -k * np.logaddexp(-e / k, -e2 / k) + k * np.log(2) * 0.15
			t, d, c = np.where(nearer, t2, t), np.where(nearer, d2, d), np.where(nearer, c2, c)
			e = np.minimum(np.minimum(e, e2), soft)
	u = t
	g = sample(coast.grain, u * 3, d / 380.0)  # grain of the sand
	f = sample(coast.foam, u * 6, (d - c) / 160.0)  # broken foam and waves
	beach, wet = np.array(colours["beach"], np.float32), np.array(colours["wet"], np.float32)
	shallow, foam = np.array(colours["shallow"], np.float32), np.array(colours["foam"], np.float32)

	# the sea: deep blue at the border of the tile, turquoise over the sand near the coast
	w = smooth(d / np.maximum(c, 1), 0.15, 1.0)[..., None]
	sea = SEA + (shallow - SEA) * w ** 1.6
	waves = (np.sin((c - d) / 16.0 + 2.2 * f) > 0.86) * smooth(d / np.maximum(c, 1), 0.35, 0.9)
	sea = sea + (foam - sea) * (0.22 * waves)[..., None]
	# foam where the sea meets the sand, broken
	surf = np.exp(-((e + 6) / 7.0) ** 2) * np.clip(0.75 + 0.35 * f, 0, 1)
	sea = sea + (foam - sea) * np.clip(surf, 0, 0.9)[..., None]

	# the beach: wet sand at the water, dry sand, then the inside shows through
	land = wet + (beach - wet) * smooth(e, 4, 22)[..., None]
	land = land * (1 + 0.06 * g)[..., None]
	alpha_land = 1 - smooth(e + 14 * f, 38, 84)

	in_sea = e < 0
	rgb = np.where(in_sea[..., None], sea, land)
	# a soft line between sand and sea
	edge = np.exp(-(e / 2.2) ** 2)[..., None]
	rgb = rgb * (1 - 0.18 * edge) + wet * 0.18 * edge
	alpha = np.where(in_sea, 1.0, alpha_land)
	rgb = np.where((d < 0)[..., None], SEA, rgb)
	# nothing outside the tile (the neighbour draws its own coast), but a margin of 6 pixels,
	# and 30 on the side of the open sea: the sea covers the 4 pixels of the inside beyond the
	# diamond (inside_pixels), even when the game shows the bitmaps small (averaged pixels)
	inside = np.abs(x - TILE_W / 2) / (TILE_W / 2) + np.abs(y - TILE_H / 2) / (TILE_H / 2) <= 1 + 6 / 540
	inside |= (d < 0) & (d > -30) & (t > -0.01) & (t < 1.01)
	return np.dstack([rgb, np.where(inside, alpha, 0) * 255])


def pixel_grid(w, h, a, d, tx, ty):
	"""Tile pixels of each pixel of a bitmap placed with (a, d, tx, ty)."""
	px, py = np.meshgrid(np.arange(w) + 0.5, np.arange(h) + 0.5)
	return a * px + tx, d * py + ty


def to_reference(x, y, placement, reference):
	"""Tile pixels -> bitmap pixels (placement) -> tile pixels of the reference placement."""
	a, d, tx, ty = placement
	ra, rd, rtx, rty = reference
	bx, by = (x - tx) / a, (y - ty) / d
	return ra * bx + rtx, rd * by + rty


# ---------------------------------------------------------------- the inside

def flowers(rgb, rng, clusters=34):
	"""Small flowers in clusters (white, yellow, a few mauve), the same at the borders of the
	tile as on the other side (each one is drawn at its place and at its places in the 8
	neighbour tiles)."""
	h, w = rgb.shape[:2]
	colours = [((255, 252, 240), (250, 214, 70)), ((255, 220, 60), (230, 150, 30)), ((214, 168, 240), (255, 236, 120))]
	for _ in range(clusters):
		cu, cv = rng.random(2)
		kind = rng.choice(3, p=[0.55, 0.33, 0.12])
		petal, heart = (np.array(c, np.float32) for c in colours[kind])
		for _ in range(int(rng.integers(5, 16))):
			fu, fv = cu + rng.normal(0, 0.022), cv + rng.normal(0, 0.022)
			r = rng.uniform(2.2, 3.4)
			for du in (-1, 0, 1):
				for dv in (-1, 0, 1):
					uu, vv = fu + du, fv + dv
					x0 = (uu - vv) * TILE_W / 2 + TILE_W / 2
					y0 = (uu + vv) * TILE_H / 2
					xa, xb = int(max(x0 - 6, 0)), int(min(x0 + 7, w))
					ya, yb = int(max(y0 - 5, 0)), int(min(y0 + 6, h))
					if xa >= xb or ya >= yb:
						continue
					yy, xx = np.mgrid[ya:yb, xa:xb] + 0.5
					d = np.hypot(xx - x0, (yy - y0) * 1.6)
					a = np.clip(r + 0.5 - d, 0, 1)[..., None]
					core = np.clip(1.2 - d, 0, 1)[..., None]
					shadow = np.clip(r + 1.5 - np.hypot(xx - x0 - 0.8, (yy - y0 - 1.2) * 1.6), 0, 1)[..., None]
					patch = rgb[ya:yb, xa:xb]
					patch *= 1 - 0.25 * shadow * (1 - a)
					patch += (petal - patch) * 0.95 * a
					patch += (heart - patch) * core
	return rgb


def inside_pixels(rgba, kind, rng):
	"""The texture of the inside with light, shade and details, seamless on the tile."""
	h, w = rgba.shape[:2]
	x, y = np.meshgrid(np.arange(w) + 0.5, np.arange(h) + 0.5)
	u = (x - TILE_W / 2) / TILE_W + y / TILE_H  # 0 on the top-left side, 1 on the bottom-right side
	v = -(x - TILE_W / 2) / TILE_W + y / TILE_H
	big = sample(periodic_noise(256, 1.6, rng), u, v)  # (the tile repeats 25 times: soft contrasts)
	mid = sample(periodic_noise(256, 1.1, rng), u * 2, v * 2)
	fine = sample(periodic_noise(512, 0.7, rng), u * 4, v * 4)
	# the original texture has dark pixels along its edge: a band around the edge (outside
	# included) takes the colours of the tile half a period away (the middle of the tile), the same
	# place for two opposite edges, so two tiles meet without a seam
	rgb = rgba[..., :3].astype(np.float32)
	near_u = np.abs(u - np.round(u)) < 12 / 1080  # (only the coordinate near an edge moves)
	near_v = np.abs(v - np.round(v)) < 12 / 1080
	band = near_u | near_v
	uw, vw = (u + 0.5 * near_u) % 1, (v + 0.5 * near_v) % 1
	xs = np.clip(((uw - vw) * TILE_W / 2 + TILE_W / 2).astype(int), 0, w - 1)
	ys = np.clip(((uw + vw) * TILE_H / 2).astype(int), 0, h - 1)
	rgb[band] = rgb[ys[band], xs[band]]
	light = 1 + 0.02 * big + 0.035 * mid + 0.02 * fine
	if kind == "sand":
		# ripples of the wind, bent by the noise
		ripple = np.sin(2 * np.pi * (u * 14 + v * 5) + 2.5 * mid)
		light = light + 0.035 * ripple * smooth(big, -0.5, 1.0)
		tint = np.array([1.0, 0.97, 0.9])
		rgb = rgb * light[..., None]
		dark = smooth(mid + 0.6 * big, 1.3, 2.2)[..., None]
		rgb = rgb * (1 - 0.6 * dark * (1 - tint))
	elif kind == "grass":
		dry = smooth(mid + 0.3 * fine, 1.0, 2.0)[..., None]
		rgb = rgb * light[..., None]
		rgb = rgb + (np.array([128, 150, 52]) - rgb) * 0.22 * dry
		clumps = smooth(fine + 0.4 * mid, 1.1, 2.1)[..., None]
		rgb = rgb * (1 - 0.14 * clumps)
	elif kind == "snow":
		shade = smooth(-big, 0.2, 1.6)[..., None]
		rgb = rgb * (1 + 0.025 * mid)[..., None]
		rgb = rgb + (np.array([196, 222, 242]) - rgb) * 0.45 * shade
		ice = smooth(mid + 0.4 * fine, 1.4, 2.1)[..., None]
		rgb = rgb + (np.array([170, 214, 240]) - rgb) * 0.4 * ice
	elif kind == "meadow":
		# lush and sunny patches, blades of grass (streaks, up on the screen), clover and flowers
		lush = smooth(big + 0.3 * mid, -0.2, 1.4)[..., None]
		rgb = rgb + (np.array([70, 160, 34]) - rgb) * 0.5 * lush
		sunny = smooth(-big + 0.5 * mid, 0.5, 1.8)[..., None]
		rgb = rgb + (np.array([178, 214, 82]) - rgb) * 0.45 * sunny
		blades = sample(periodic_noise(512, 0.35, rng), (u - v) * 6, (u + v) * 2)
		rgb = rgb * (1 + 0.035 * big + 0.03 * mid + 0.05 * blades)[..., None]
		clover = smooth(fine + 0.5 * mid, 1.2, 2.0)[..., None]
		rgb = rgb + (np.array([56, 132, 30]) - rgb) * 0.3 * clover
		rgb = flowers(rgb, rng)
	elif kind == "rock":
		rgb = rgb * light[..., None]
		cracks = np.exp(-(fine * 3.0) ** 2) * smooth(mid, -0.2, 0.8)
		rgb = rgb * (1 - 0.25 * cracks)[..., None]
		stones = smooth(big + mid, 1.3, 2.2)[..., None]
		rgb = rgb + (np.array([96, 60, 48]) - rgb) * 0.4 * stones
	out = rgba.astype(np.float32).copy()
	out[..., :3] = np.clip(rgb, 0, 255)
	# the texture goes on 4 pixels beyond the diamond, fully opaque (all the effects are periodic)
	near = np.abs(x - TILE_W / 2) / (TILE_W / 2) + np.abs(y - TILE_H / 2) / (TILE_H / 2) <= 1 + 4 / 540
	out[..., 3] = np.where(near, 255, rgba[..., 3])
	return out


# ---------------------------------------------------------------- the sprite

def make(ground, src, dst, seed=7):
	colours = GROUNDS[ground]
	rng = np.random.default_rng(seed)
	version, body = read_swf(src)
	payloads = {}
	shapes = {}
	for code, _, s, e in tags(body):
		if code in (21, 35):
			payloads[struct.unpack_from("<H", body, s)[0]] = (code, body[s:e])
		elif code in (2, 22, 32):
			shapes[struct.unpack_from("<H", body, s)[0]] = bitmap_fills(body[s:e], code)
	timeline = frames(body)
	if "beach" not in colours:
		return _write(body, version, dst, payloads, _inside_only(payloads, shapes, colours, rng), ground)
	if len(timeline) < 13:
		raise SystemExit(f"{src}: {len(timeline)} frames, no shore")

	def chars(frame):
		return [cid for _, (cid, _) in sorted(timeline[frame - 1].items()) if cid in shapes]

	inside_shape = chars(3)[0] if chars(3) else chars(6)[0]
	inside_bitmap = shapes[inside_shape][0][0]
	right = [c for c in chars(9) if all(b != inside_bitmap for b, _ in shapes[c])][0]
	strip, reference = shapes[right][0]
	coast = Coast(rng)
	new = {}

	# the strip
	im = read_bitmap(payloads[strip][1], payloads[strip][0])
	x, y = pixel_grid(im.size[0], im.size[1], *reference)
	new[strip] = shore_pixels(coast, colours, x, y)

	# the patches of the corners: drawn over the two strips of the corner
	for frame in (10, 11, 12, 13):
		for cid in chars(frame):
			fills = shapes[cid]
			strips = [m for b, m in fills if b == strip]
			for bid, placement in fills:
				if bid in (strip, inside_bitmap) or bid in new or len(strips) < 2:
					continue
				pim = read_bitmap(payloads[bid][1], payloads[bid][0])
				px, py = pixel_grid(pim.size[0], pim.size[1], *placement)
				sides = [Coast.place(*to_reference(px, py, m, reference)) for m in strips]
				t0, d0 = sides[0]
				x0 = 2160 - t0 * 1080
				y0 = 540 + (2160 - x0) * 0.5 - d0
				new[bid] = shore_pixels(coast, colours, x0, y0, extra=sides[1:])

	# the inside
	im = read_bitmap(payloads[inside_bitmap][1], payloads[inside_bitmap][0])
	new[inside_bitmap] = inside_pixels(np.asarray(im).astype(np.float32), colours["inside"], rng)

	_write(body, version, dst, payloads, new, ground, f" (strip {strip}, inside {inside_bitmap})")


def _inside_only(payloads, shapes, colours, rng):
	"""The bitmap of the inside of a ground without shore: the one of the first shape."""
	bid = shapes[min(shapes)][0][0]
	im = read_bitmap(payloads[bid][1], payloads[bid][0])
	return {bid: inside_pixels(np.asarray(im).astype(np.float32), colours["inside"], rng)}


def _write(body, version, dst, payloads, new, ground, note=""):
	out = bytearray()
	for code, tag_start, s, e in tags(body):
		if code is None:
			out += body[:e]
			continue
		cid = struct.unpack_from("<H", body, s)[0] if code in (21, 35) else None
		if cid in new:
			payload = bitmap_payload(cid, new[cid])
			out += struct.pack("<HI", (35 << 6) | 0x3F, len(payload)) + payload
		else:
			out += body[tag_start:e]
	with open(dst, "wb") as f:
		f.write(b"CWS" + bytes([version]) + struct.pack("<I", len(out) + 8) + zlib.compress(bytes(out), 9))
	print(f"{dst}: {ground}, bitmaps {sorted(new)}{note}")


def main(argv):
	p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	p.add_argument("ground", choices=sorted(GROUNDS))
	p.add_argument("src")
	p.add_argument("dst")
	p.add_argument("--seed", type=int, default=7)
	a = p.parse_args(argv)
	make(a.ground, a.src, a.dst, a.seed)
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
