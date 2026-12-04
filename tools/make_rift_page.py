"""Paints the eighth page of the map of the quests: the Steel Rift (config/content/saga_rift.json).

The page (assets/images_new/quests_manager_img_8.jpg, 723x562, shown by
tools/patch_client_quest_pages.py) is drawn in the style of the pages of the game:

- the sea: the colour of the sea of the pages of the game, row by row (the median of their sea
  pixels), and the top of page 7 (its clouds and its title banner) with a new title, written
  with a rounded bold font (--font, e.g. Lilita One; Inter Black if not given);
- the rift: a glowing crack in the sky, under the title, where the Steel Era comes through;
- the trails between the islands, in the order of the chapters;
- one island per chapter, a small model of its map: the ground of the map (rendered by
  tools/preview_island.py, cut to a rounded island with a beach, a cliff, a white rim and the
  shallow water around it) and the sprites of Social Wars that live there (turrets, buildings,
  units), rendered by tools/render_creature.py;
- the sea at the bottom, between the islands: a sandbank (cut from page 3) with a rocket fallen
  from the rift, a warship of the Steel Era (sprites of Social Wars that are not in the game:
  --sw) and a rock with grass in the corner (cut from page 2).

The anchors of the islands (x, y of the "isles" of the saga: the place of the button of the
island, page 8 begins at x = 7 x 723) are printed: they are the ones of tools/make_rift_saga.py.

The page 7 is read from git (ORIGINAL, the commit with the pages of the original game) and the
random parts have fixed seeds: running the tool again gives the same picture.

Usage: python tools/make_rift_page.py <work folder> [--render --sw <socialwarriors folder>] [--font <file.ttf>]
  --render: render the grounds and the sprites first (in the work folder; needs Node and
            Playwright, as tools/render_creature.py)
  --sw:     the folder of Social Wars, for the sprites of the sea that are not in the game
"""
import io
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_creature import _rgb_to_hsv  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = "assets/images_new/quests_manager_img_{}.jpg"
ORIGINAL = "e7c7fd6"  # commit with the pages of the original game
PAGE = 8
W, H = 723, 562
TITLE = "- STEEL RIFT MAP -"
SEA_RENDER = (46, 148, 230)  # the background of tools/preview_island.py

# the sprites: img_name -> (scale of the render, symbol or None). The root of a turret shows the
# turret and the flames of a damaged building: the symbol of the turret alone (its first child)
SPRITES = {
	"0183_orc_house_m": (0.7, None), "0189_orc_turret_2_m": (0.8, 4), "1122_orc_basic_gun_2": (0.8, None),
	"1109_orco_jinete_m_2": (0.8, None), "0177_orc_soldier_academy_1_m": (0.6, None),
	"212_dwarf_soldier_academy": (0.6, None), "221_dwarf_turret_2": (0.8, 3),
	"1158_viking_copter_II": (0.8, None), "1161_viking_rune_golem": (0.8, None),
	"226_alien_turret_1": (0.8, 3), "1147_alien_bull_s": (0.8, None), "1148_alien_claws_s": (0.8, None),
	"1130_xplosive_boss_2": (0.8, None),
	"229_spider_turret_1": (0.8, 3), "1143_melee_spider_s": (0.8, None), "1144_ranged_spider_s": (0.8, None),
	"1217_brutus_mech": (0.8, None),
	"248_avatar_deco": (0.6, None), "245_avatar_turret": (0.8, None), "1228_nebula_monster": (0.8, None),
	"1199_nebular_dragon_rider": (0.8, None),
}

# ground (sprite of tools/preview_island.py), beach, cliff colours (top, bottom)
GROUNDS = {
	"terrenoselva": ((224, 200, 140), (120, 104, 82), (70, 60, 50)),
	"terrenohielo": ((246, 252, 255), (150, 196, 228), (86, 128, 172)),
	"terrenodesierto": ((246, 222, 160), (196, 146, 82), (128, 88, 48)),
	"terrenomineral": ((176, 120, 96), (104, 70, 60), (60, 40, 38)),
}

# chapters: ground, island centre in the page, island width, seed of its shape,
# sprites: (img_name, height, dx, dy of the feet from the centre), in any order
THUMB, ISLAND_IMG = 90, "isladangerous"  # the thumbnails of the islands (img_name of item 1506)

CHAPTERS = [
	{"name": "Iron Fang Isle", "island": 6321, "ground": "terrenoselva", "centre": (138, 196), "width": 214, "seed": 11,
		"sprites": [("0177_orc_soldier_academy_1_m", 66, -46, 4), ("0189_orc_turret_2_m", 62, 52, -12),
			("0183_orc_house_m", 44, 18, 12), ("1122_orc_basic_gun_2", 30, -8, 34),
			("1109_orco_jinete_m_2", 46, 58, 36)]},
	{"name": "Frostforge", "island": 6322, "ground": "terrenohielo", "centre": (150, 432), "width": 214, "seed": 12,
		"sprites": [("212_dwarf_soldier_academy", 64, -42, 2), ("221_dwarf_turret_2", 60, 56, -12),
			("1161_viking_rune_golem", 54, 18, 34), ("1158_viking_copter_II", 50, -14, -50)]},
	{"name": "Xeno Dunes", "island": 6323, "ground": "terrenodesierto", "centre": (362, 336), "width": 220, "seed": 13,
		"sprites": [("226_alien_turret_1", 56, -62, -6), ("1130_xplosive_boss_2", 58, 44, -2),
			("1147_alien_bull_s", 52, -12, 26), ("1148_alien_claws_s", 44, 52, 38)]},
	{"name": "Steelweb Mire", "island": 6324, "ground": "terrenomineral", "centre": (588, 196), "width": 214, "seed": 14,
		"sprites": [("229_spider_turret_1", 58, 58, -10), ("1217_brutus_mech", 72, -36, 12),
			("1143_melee_spider_s", 28, 30, 24), ("1144_ranged_spider_s", 28, 62, 38),
			("1143_melee_spider_s", 26, 4, 40)]},
	{"name": "The Nebular Gate", "island": 6325, "ground": "terrenoselva", "centre": (580, 438), "width": 224, "seed": 15,
		"sprites": [("248_avatar_deco", 74, -58, 0), ("245_avatar_turret", 60, 62, -10),
			("1228_nebula_monster", 66, 4, 36), ("1199_nebular_dragon_rider", 80, 26, -36)]},
]
# the sea at the bottom of the page, between the islands: sprites of Social Wars that are not in the
# game (rendered from the sprites of Social Wars, --sw): img_name -> (scale of the render, symbol or
# None). The ship turns: the symbol of one of its directions (sailing to the right, with its wake)
SW_SPRITES = {"10053_lost_rocket": (0.8, None), "1019_ship_m2": (0.8, 121)}
# decorations of the sea: a part of a page of the game ("cut": page, box, scale, cut from its sea)
# and sprites, like the islands; a sandbank with a rocket fallen from the rift, a warship of the
# Steel Era, a rock with grass in the corner (as on page 2)
DECOR = [
	{"centre": (392, 520), "cut": (3, (42, 412, 181, 472), 0.85),
		"sprites": [("10053_lost_rocket", 40, -14, 8)]},
	{"centre": (250, 528), "sprites": [("1019_ship_m2", 54, 0, 27)]},
	{"centre": (676, 530), "cut": (2, (628, 497, 711, 548), 0.9), "sprites": []},
]
RIFT = ((236, 158), (498, 120))  # ends of the crack in the sky
BUTTON = 62  # the button of an island is drawn this many pixels above its anchor


def original(page):
	data = subprocess.run(["git", "show", f"{ORIGINAL}:{PAGES.format(page)}"], cwd=ROOT,
		capture_output=True, check=True).stdout
	return Image.open(io.BytesIO(data)).convert("RGB")


def sea():
	"""The sea of the pages of the game: for each row, the median of their pixels of open sea."""
	rows = np.zeros((H, 3))
	stack = [np.asarray(original(p)).astype(np.float32) for p in range(1, 8)]
	for y in range(H):
		pix = np.concatenate([s[y] for s in stack])
		h, s, v = _rgb_to_hsv(pix[None].astype(np.uint8))
		ok = ((h > 0.5) & (h < 0.6) & (s > 0.55) & (v > 0.6))[0]
		rows[y] = np.median(pix[ok], axis=0) if ok.sum() > 50 else rows[y - 1]
	# smooth the rows (the medians jump a little where the islands are)
	k = np.ones(31) / 31
	smooth = np.stack([np.convolve(np.pad(rows[:, c], 15, mode="edge"), k, "valid") for c in range(3)], 1)
	img = np.repeat(smooth[:, None, :], W, axis=1)
	return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")


def cutout(page, box):
	"""A decoration of a page of the game (RGBA): the box, without the sea of the page (row by row,
	the colour of the sea just left and right of the box, its pixels of sea only), the colours
	unmixed from the sea where the edge is soft."""
	im = np.asarray(original(page)).astype(np.float32)
	x0, y0, x1, y1 = box
	side = np.concatenate([im[y0:y1, max(0, x0 - 24):x0], im[y0:y1, x1:x1 + 24]], axis=1)
	h, s, v = _rgb_to_hsv(side.astype(np.uint8))
	sea_px = (h > 0.5) & (h < 0.6) & (s > 0.5)  # not a neighbour of the decoration
	bg = np.stack([np.median(row[ok] if ok.sum() > 4 else row, axis=0) for row, ok in zip(side, sea_px)])[:, None, :]
	part = im[y0:y1, x0:x1]
	a = np.clip((np.sqrt(((part - bg) ** 2).sum(-1)) - 10) / 50, 0, 1)
	# no hard line where the box cuts the shallow water: the alpha fades out at the edges of the box
	ramp = lambda n: np.minimum(np.minimum(np.arange(n), np.arange(n)[::-1]) / 5, 1)
	a = (a * ramp(y1 - y0)[:, None] * ramp(x1 - x0)[None, :])[..., None]
	rgb = (part - (1 - a) * bg) / np.maximum(a, 0.02)
	return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), a[..., 0] * 255]).astype(np.uint8), "RGBA")


def top_of_page7(base, font_path):
	"""The clouds and the banner of the top of page 7, with the new title."""
	top = original(7).crop((0, 0, W, 104))
	# what is not sea in the strip (clouds, banner) with a soft edge; the sea stays ours
	rgb = np.asarray(top)
	h, s, v = _rgb_to_hsv(rgb)
	thing = ~((h > 0.5) & (h < 0.6) & (s > 0.5))
	thing[90:] = False  # the dragon of page 7 begins below the banner
	alpha = Image.fromarray(np.where(thing, 255, 0).astype(np.uint8), "L")
	# (an opening first: the specks of the islands of page 7 just below the strip go away)
	alpha = alpha.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(1.2))
	layer = top.convert("RGBA")
	layer.putalpha(alpha)
	base.alpha_composite(layer, (0, 0))
	# the title: the plate of the banner is drawn again under the text (each row the colour of a
	# column of the plate with no text), then the new text
	px = np.asarray(base).copy()
	x0, x1, y0, y1, src = 205, 552, 28, 80, 201
	px[y0:y1, x0:x1] = px[y0:y1, src:src + 1]
	base.paste(Image.fromarray(px), (0, 0))
	if font_path and os.path.isfile(font_path):
		size, font = 40, None
		while size > 20:
			font = ImageFont.truetype(font_path, size)
			if font.getbbox(TITLE)[2] <= x1 - x0 - 8:
				break
			size -= 1
	else:
		font = ImageFont.truetype("/usr/share/fonts/opentype/inter/InterDisplay-Black.otf", 30)
	d = ImageDraw.Draw(base)
	bx = d.textbbox((0, 0), TITLE, font=font, stroke_width=3)
	tx = (x0 + x1) // 2 - (bx[2] - bx[0]) // 2 - bx[0]
	ty = (y0 + y1) // 2 - (bx[3] - bx[1]) // 2 - bx[1] + 1
	shadow = Image.new("RGBA", base.size, (0, 0, 0, 0))
	ImageDraw.Draw(shadow).text((tx + 1, ty + 2), TITLE, font=font, fill=(10, 50, 48, 160), stroke_width=3,
		stroke_fill=(10, 50, 48, 160))
	base.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(1)))
	d.text((tx, ty), TITLE, font=font, fill=(255, 255, 255), stroke_width=3, stroke_fill=(18, 72, 70))


def rift(base):
	"""A jagged crack of light in the sky: a dark core, cyan and violet glows, sparks."""
	rng = np.random.default_rng(7)
	(ax, ay), (bx, by) = RIFT
	n = 9
	pts = []
	for i in range(n + 1):
		t = i / n
		w = math.sin(math.pi * t)  # the crack is wide in the middle, thin at its ends
		x = ax + (bx - ax) * t + rng.uniform(-6, 6) * w
		y = ay + (by - ay) * t + rng.uniform(-16, 16) * w
		pts.append((x, y, w))
	glow = Image.new("RGBA", base.size, (0, 0, 0, 0))
	g = ImageDraw.Draw(glow)
	for width, colour in ((90, (150, 70, 255, 110)), (56, (90, 200, 255, 170)), (30, (210, 248, 255, 235))):
		for (x0, y0, w0), (x1, y1, w1) in zip(pts, pts[1:]):
			g.line((x0, y0, x1, y1), fill=colour, width=max(2, int(width * (w0 + w1) / 2) + 2))
	glow = glow.filter(ImageFilter.GaussianBlur(9))
	base.alpha_composite(glow)
	core = Image.new("RGBA", base.size, (0, 0, 0, 0))
	c = ImageDraw.Draw(core)
	upper = [(x, y - 13 * w - 1) for x, y, w in pts]
	lower = [(x, y + 13 * w + 1) for x, y, w in reversed(pts)]
	c.polygon(upper + lower, fill=(255, 255, 255, 255))
	inner_up = [(x, y - 9.5 * w) for x, y, w in pts]
	inner_low = [(x, y + 9.5 * w) for x, y, w in reversed(pts)]
	c.polygon(inner_up + inner_low, fill=(24, 12, 48, 255))
	# the Steel Era behind the crack: a few lights
	for _ in range(18):
		i = rng.integers(2, n - 1)
		x, y, w = pts[i]
		r = rng.uniform(0.8, 1.8)
		lx, ly = x + rng.uniform(-10, 10), y + rng.uniform(-5, 5) * w
		c.ellipse((lx - r, ly - r, lx + r, ly + r), fill=(150, 230, 255, 255))
	base.alpha_composite(core.filter(ImageFilter.GaussianBlur(0.6)))
	# sparks and small lightnings around the crack
	sparks = Image.new("RGBA", base.size, (0, 0, 0, 0))
	s = ImageDraw.Draw(sparks)
	for _ in range(16):
		i = rng.integers(1, n)
		x, y, w = pts[i]
		ang = rng.uniform(0, 2 * math.pi)
		px, py = x, y
		for _ in range(4):
			ang += rng.uniform(-0.7, 0.7)
			nx, ny = px + math.cos(ang) * rng.uniform(6, 12), py + math.sin(ang) * rng.uniform(4, 9)
			s.line((px, py, nx, ny), fill=(225, 250, 255, 235), width=2)
			px, py = nx, ny
	base.alpha_composite(sparks)


def trails(base, centres):
	"""The pale trails of the pages of the game, from one island to the next."""
	layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
	d = ImageDraw.Draw(layer)
	for (x0, y0), (x1, y1) in zip(centres, centres[1:]):
		mx, my = (x0 + x1) / 2, (y0 + y1) / 2
		# a curve that bends away from the middle of the page
		nx, ny = -(y1 - y0), x1 - x0
		norm = math.hypot(nx, ny) or 1
		side = 1 if (mx - W / 2) * nx + (my - H / 2) * ny > 0 else -1
		cx, cy = mx + side * nx / norm * 40, my + side * ny / norm * 40
		pts = [((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1,
			(1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t * t * y1) for t in np.linspace(0, 1, 40)]
		d.line(pts, fill=(255, 255, 255, 70), width=16, joint="curve")
	base.alpha_composite(layer.filter(ImageFilter.GaussianBlur(2)))


def island_shape(width, seed):
	"""Alpha of a rounded, uneven isometric island (2:1), width x width/2 (+ margin)."""
	rng = np.random.default_rng(seed)
	h = width // 2
	yy, xx = np.mgrid[0:h + 1, 0:width + 1].astype(np.float32)
	u = (xx - width / 2) / (width / 2)
	v = (yy - h / 2) / (h / 2)
	diamond = np.abs(u) + np.abs(v)
	ellipse = np.sqrt(u * u + v * v)
	r = 0.55 * diamond + 0.45 * ellipse
	ang = np.arctan2(v, u)
	wobble = np.zeros_like(ang)
	for k, amp in ((3, 0.05), (5, 0.035), (8, 0.02)):
		wobble += amp * np.sin(k * ang + rng.uniform(0, 2 * math.pi))
	return np.clip((1.0 + wobble - r) * 40, 0, 1)


def island(work, ground, width, seed):
	"""The island: the ground of the map, a beach, a cliff, a white rim and the shallow water."""
	beach, cliff_top, cliff_bottom = GROUNDS[ground]
	shape = island_shape(width, seed)
	h = shape.shape[0]
	tex = Image.open(os.path.join(work, f"{ground}.png")).convert("RGB")
	# the inside of the ground of the map (away from its coast), scaled to the island
	tw, th = tex.size
	inner = tex.crop((tw // 2 - 330, th // 2 - 165, tw // 2 + 330, th // 2 + 165))
	top = np.asarray(inner.resize((shape.shape[1], h), Image.LANCZOS)).astype(np.float32)
	# the beach: a band along the edge of the top
	edge = Image.fromarray((shape * 255).astype(np.uint8), "L").filter(ImageFilter.MinFilter(7))
	inside = np.asarray(edge.filter(ImageFilter.GaussianBlur(1.5))).astype(np.float32)[..., None] / 255
	top = top * inside + np.array(beach, np.float32) * (1 - inside)
	cliff = 13
	margin = 24
	cw, ch = shape.shape[1] + 2 * margin, h + cliff + 2 * margin
	out = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
	top_a = np.zeros((ch, cw), np.float32)
	top_a[margin:margin + h, margin:margin + shape.shape[1]] = shape
	# the cliff: the top pushed down, its colour from the top to the bottom of the cliff
	side_a = np.zeros_like(top_a)
	side_rgb = np.zeros((ch, cw, 3), np.float32)
	for k in range(1, cliff + 1):
		shifted = np.roll(top_a, k, axis=0)
		t = k / cliff
		colour = np.array(cliff_top, np.float32) * (1 - t) + np.array(cliff_bottom, np.float32) * t
		new = shifted > side_a
		side_rgb[new] = colour
		side_a = np.maximum(side_a, shifted)
	# rocks on the cliff: darker vertical strokes
	rng = np.random.default_rng(seed + 100)
	stripes = rng.uniform(0.82, 1.08, cw)
	side_rgb *= stripes[None, :, None]
	whole = np.maximum(top_a, side_a)
	# white rim and shallow water around the island, as on the pages of the game
	whole_im = Image.fromarray((whole * 255).astype(np.uint8), "L")
	rim = np.asarray(whole_im.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(0.8))).astype(np.float32) / 255
	shallow = np.asarray(whole_im.filter(ImageFilter.MaxFilter(13)).filter(ImageFilter.GaussianBlur(4))).astype(np.float32) / 255
	rgb = np.zeros((ch, cw, 3), np.float32)
	a = np.zeros((ch, cw), np.float32)
	layers = [
		(np.array((150, 235, 250), np.float32), shallow * 0.55),
		(np.array((255, 255, 255), np.float32), rim),
		(side_rgb, side_a),
	]
	top_rgb = np.zeros((ch, cw, 3), np.float32)
	top_rgb[margin:margin + h, margin:margin + shape.shape[1]] = top
	layers.append((top_rgb, top_a))
	for colour, alpha in layers:
		al = alpha[..., None]
		rgb = colour * al + rgb * (1 - al)
		a = alpha + a * (1 - alpha)
	out = Image.fromarray(np.dstack([np.clip(rgb, 0, 255), np.clip(a * 255, 0, 255)]).astype(np.uint8), "RGBA")
	return out, (margin + shape.shape[1] // 2, margin + h // 2)


def sprite(work, name, height):
	im = Image.open(os.path.join(work, f"{name}.png")).convert("RGBA")
	im = im.crop(im.getbbox())
	k = height / im.height
	return im.resize((max(1, round(im.width * k)), height), Image.LANCZOS)


def island_model(work, ch):
	"""The island of a chapter with its sprites (RGBA), its centre in the middle of the picture
	(without "ground": the sprites alone, at sea)."""
	if "ground" in ch:
		im, (ox, oy) = island(work, ch["ground"], ch["width"], ch["seed"])
	elif "cut" in ch:
		page, box, scale = ch["cut"]
		im = cutout(page, box)
		im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
		ox, oy = im.width // 2, im.height // 2
	else:
		im, (ox, oy) = Image.new("RGBA", (1, 1)), (0, 0)
	half = max(ox, oy, im.width - ox, im.height - oy) + 160
	model = Image.new("RGBA", (2 * half, 2 * half))
	model.alpha_composite(im, (half - ox, half - oy))
	for name, height, dx, dy in sorted(ch["sprites"], key=lambda s: s[3]):
		sp = sprite(work, name, height)
		model.alpha_composite(sp, (half + dx - sp.width // 2, half + dy - sp.height))
	return model


def thumbnail(model, island_id):
	"""assets/buildingthumbs/<id>_<img>.jpg: the island item of the chapter in the encyclopedia (all the
	islands of the quests share one img_name, the thumbnail of an item id comes first)."""
	im = model.crop(model.getchannel("A").point(lambda a: 255 if a > 60 else 0).getbbox())
	k = (THUMB - 4) / max(im.size)
	im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
	out = Image.new("RGB", (THUMB, THUMB), (255, 255, 255))
	out.paste(im, ((THUMB - im.width) // 2, (THUMB - im.height) // 2), im)
	out.save(os.path.join(ROOT, "assets", "buildingthumbs", f"{island_id}_{ISLAND_IMG}.jpg"), quality=90)


def paint(work, font_path):
	base = sea().convert("RGBA")
	top_of_page7(base, font_path)
	trails(base, [ch["centre"] for ch in CHAPTERS])
	rift(base)
	for ch in DECOR + CHAPTERS:
		model = island_model(work, ch)
		cx, cy = ch["centre"]
		x, y = cx - model.width // 2, cy - model.height // 2
		box = (max(0, -x), max(0, -y), min(model.width, base.width - x), min(model.height, base.height - y))
		base.alpha_composite(model, (max(0, x), max(0, y)), box)
		if "island" in ch:
			thumbnail(model, ch["island"])
	path = os.path.join(ROOT, PAGES.format(PAGE))
	base.convert("RGB").save(path, "JPEG", quality=92, subsampling=0)
	print(path)
	for ch in CHAPTERS:
		cx, cy = ch["centre"]
		print(f"  {ch['name']}: x {(PAGE - 1) * W + cx}, y {cy + BUTTON}")


def render_all(work, sw):
	from preview_island import main as preview
	from render_creature import render
	for ground in GROUNDS:
		if preview([ground, "coast", os.path.join(work, f"{ground}.png")]):
			sys.exit(1)
	for name, (scale, symbol) in SPRITES.items():
		if not render(name, os.path.join(work, f"{name}.png"), scale, 300, 560, symbol):
			sys.exit(1)
	for name, (scale, symbol) in SW_SPRITES.items():
		swf = os.path.join(sw or "", "assets", "sprites", f"{name}.swf")
		if not sw or not render(name, os.path.join(work, f"{name}.png"), scale, 300, 330, symbol, swf=swf):
			print(f"{name}: needs --sw <socialwarriors folder>")
			sys.exit(1)


if __name__ == "__main__":
	if len(sys.argv) < 2:
		print(__doc__)
		sys.exit(2)
	folder = sys.argv[1]
	args = sys.argv[2:]
	font = args[args.index("--font") + 1] if "--font" in args else None
	sw = args[args.index("--sw") + 1] if "--sw" in args else None
	os.makedirs(folder, exist_ok=True)
	if "--render" in args:
		render_all(folder, sw)
	paint(folder, font)
