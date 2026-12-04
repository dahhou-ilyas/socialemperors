"""Paints the islands of the Black Moon Eclipse on the map of the quests.

The map of the quests (assets/images_new/quests_manager_img_<page>.jpg, 723x562) shows three
grey "?" silhouettes where the original game never opened an island: page 6 (two) and page 7
(one). config/content/saga_eclipse.json puts the three chapters of the saga there. This tool
paints each chapter in its slot:

- the silhouette (and its glow) is erased: its pixels are filled from the sea around them;
- an island of another page of the map is cut out (its sea is keyed out), given the colours of
  the eclipse and put in the slot;
- the creatures of the chapter are put on the island: pictures of their animations, rendered
  with tools/render_creature.py (in the cutouts folder, <img_name>.png; with --render, the
  tool renders them first, with the settings of RENDER).

The pages are read from git (ORIGINAL, the last commit with the untouched pages), so running
the tool again gives the same pictures.

Usage: python tools/make_isle_art.py <cutouts folder> [--render]
"""
import io
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_creature import Recolor, _rgb_to_hsv  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = "assets/images_new/quests_manager_img_{}.jpg"
ORIGINAL = "e7c7fd6"  # commit with the pages of the original game

# eclipse colours: reds, oranges and yellows (lava, fire, crystals) turn violet
LAVA = Recolor(275, 1.0, 0.82, hue_range=(300, 70))
# black frost: every colour (lava, fire, crystals, the egg) turns to a dark indigo ice
FROST = Recolor(0, 1.0, 0.8, colorize=(228, 0.5))

# tools/render_creature.py settings of each creature: scale, x, y, symbol (DefineSprite id)
RENDER = {  # the idle animation of each creature, three quarters front
	"se_eclipse_golem": (0.75, 300, 300, 197),
	"se_moonless_wolf": (1.0, 300, 300, 28),
	"se_nyxara": (2.2, 300, 420, 64),  # attacking: the wand up
	"se_eclipse_colossus": (0.6, 300, 520, 260),
	"se_eclipse_dragon": (0.5, 300, 330, 186),
	"se_silvermoon_werewolf": (1.0, 300, 300, 28),
	"se_nyxara_queen": (2.2, 300, 420, 64),  # the giant queen: her darker colours, the wand up
}

CHAPTERS = [
	# (page, silhouette box, island: (page, crop box, seed in the crop, recolour),
	#  island centre in the page, creatures: (img_name, height, x, y of the feet, from the centre))
	{
		"name": "Ashmoon Isle",
		"page": 6, "slot": (495, 68, 700, 268), "banner": (491, 75, 566, 87, 490),
		"island": (1, (0, 250, 330, 420), (110, 90), LAVA),
		"centre": (600, 190),
		"creatures": [("se_eclipse_golem", 112, -55, 25), ("se_moonless_wolf", 82, 48, 38)],
	},
	{
		"name": "Blackfrost Isle",
		"page": 6, "slot": (470, 330, 650, 522),
		"island": (2, (440, 315, 705, 505), (70, 95), FROST),
		"centre": (565, 440),
		"creatures": [("se_eclipse_colossus", 146, -12, 40), ("se_silvermoon_werewolf", 74, 66, 44)],
	},
	{
		"name": "Black Moon Throne",
		"page": 7, "slot": (462, 312, 648, 508),
		"island": (4, (490, 60, 723, 250), (120, 110), LAVA, 0.42, [(0, 60, 44, 84)]),  # the path on the left
		"centre": (560, 428),
		"creatures": [("se_eclipse_dragon", 132, 16, -4), ("se_nyxara", 88, -42, 40)],
	},
	{
		"name": "Total Eclipse",  # where the map had a grey rock, on the left of page 7
		"page": 7, "remove": (0, 312, 142, 420),
		"island": (4, (230, 100, 450, 330), (110, 150), LAVA), "island_scale": 0.86,
		"centre": (88, 402),
		"creatures": [("se_nyxara_queen", 136, 0, 26)],
	},
]


def original(page):
	data = subprocess.run(["git", "show", f"{ORIGINAL}:{PAGES.format(page)}"], cwd=ROOT,
		capture_output=True, check=True).stdout
	return Image.open(io.BytesIO(data)).convert("RGB")


def sea_mask(rgb, sat=0.42):
	"""True where the pixel is sea (light blue): open sea, and with a lower `sat` the shallows."""
	h, s, v = _rgb_to_hsv(rgb)
	return (h > 0.47) & (h < 0.62) & (s > sat) & (v > 0.55)


def flood(mask, seeds):
	"""Pixels of `mask` connected (4 neighbours) to one of the seeds."""
	cur = np.zeros_like(mask)
	for x, y in seeds:
		if mask[y, x]:
			cur[y, x] = True
	while True:
		grown = cur.copy()
		grown[1:] |= cur[:-1]
		grown[:-1] |= cur[1:]
		grown[:, 1:] |= cur[:, :-1]
		grown[:, :-1] |= cur[:, 1:]
		grown &= mask
		if (grown == cur).all():
			return cur
		cur = grown


def cut_island(page, box, seed, recolor, sea_sat=0.42, clear=()):
	"""The island of the page at `seed` (in the crop box), recoloured, with its white shore.
	clear: boxes of the crop to leave out (a path of the map that touches the shore)."""
	rgb = np.asarray(original(page).crop(box))
	h, w = rgb.shape[:2]
	sea = sea_mask(rgb, sea_sat)
	border = [(x, 0) for x in range(w)] + [(x, h - 1) for x in range(w)] + \
		[(0, y) for y in range(h)] + [(w - 1, y) for y in range(h)]
	outer = flood(sea, border)
	island = flood(~outer, [seed])  # the island and its white shore, holes included
	for x0, y0, x1, y1 in clear:
		island[y0:y1, x0:x1] = False
	alpha = Image.fromarray(np.where(island, 255, 0).astype(np.uint8), "L")
	alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))
	new = recolor.array(rgb)
	# the white of the shores and of the snow stays white
	hh, ss, vv = _rgb_to_hsv(rgb)
	white = (np.clip((0.16 - ss) / 0.08, 0, 1) * np.clip((vv - 0.8) / 0.1, 0, 1))[..., None]
	new = (new * (1 - white) + rgb * white).astype(np.uint8)
	im = Image.fromarray(new, "RGB").convert("RGBA")
	im.putalpha(alpha)
	return im.crop(im.getbbox())


def erase(page_im, box, grow=16, banner=None, what="silhouette"):
	"""Fills the grey silhouette of the box (and its glow) with the sea around it.

	banner: (x0, y0, x1, y1, source x) where the silhouette covers the end of the title banner:
	the banner is drawn again there (each row gets the colour of the source column, the banner
	is straight) and the sea under it is filled without its colours."""
	x0, y0, x1, y1 = box
	rgb = np.asarray(page_im).astype(np.float32).copy()
	keep = np.zeros(rgb.shape[:2], bool)
	if banner:
		bx0, by0, bx1, by1, src = banner
		rgb[by0:by1, bx0:bx1] = rgb[by0:by1, src:src + 1]
		keep[by0:by1, bx0:bx1] = True
	region = rgb[y0:y1, x0:x1]
	h, s, v = _rgb_to_hsv(region.astype(np.uint8))
	if what == "silhouette":
		dark = (s < 0.18) & (v < 0.62)
	else:  # a decoration of the map: everything that is not open sea
		dark = ~sea_mask(region.astype(np.uint8))
	hh, ww = dark.shape
	border = [(x, 0) for x in range(ww)] + [(x, hh - 1) for x in range(ww)] + \
		[(0, y) for y in range(hh)] + [(ww - 1, y) for y in range(hh)]
	shape = ~flood(~dark, border)  # the silhouette with the "?" inside
	m = Image.fromarray(np.where(shape, 255, 0).astype(np.uint8), "L").filter(ImageFilter.MaxFilter(2 * grow + 1))
	mask = np.zeros(rgb.shape[:2], bool)
	mask[y0:y1, x0:x1] = np.asarray(m) > 0
	painted = rgb[keep]
	mask |= keep
	# diffusion from the edge of the hole, coarse to fine
	out = rgb.copy()
	known = ~mask
	ys, xs = np.nonzero(mask)
	ph, pw = mask.shape
	by0, by1 = max(ys.min() - 2, 0), min(ys.max() + 3, ph)
	bx0, bx1 = max(xs.min() - 2, 0), min(xs.max() + 3, pw)
	sub = out[by0:by1, bx0:bx1]
	k = known[by0:by1, bx0:bx1]
	sub[~k] = sub[k].mean(axis=0)
	for _ in range(1500):
		avg = (np.roll(sub, 1, 0) + np.roll(sub, -1, 0) + np.roll(sub, 1, 1) + np.roll(sub, -1, 1)) / 4
		sub[~k] = avg[~k]
	out[by0:by1, bx0:bx1] = sub
	out[keep] = painted
	return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def black_moon(pim, x, y, r):
	"""A black moon in eclipse: a violet glow, the dark disc and a thin bright ring."""
	size = r * 6
	glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
	from PIL import ImageDraw
	d = ImageDraw.Draw(glow)
	c = size // 2
	d.ellipse((c - r * 1.6, c - r * 1.6, c + r * 1.6, c + r * 1.6), fill=(170, 60, 255, 170))
	glow = glow.filter(ImageFilter.GaussianBlur(r * 0.6))
	d = ImageDraw.Draw(glow)
	d.ellipse((c - r - 2, c - r - 2, c + r + 2, c + r + 2), fill=(235, 200, 255, 255))
	d.ellipse((c - r, c - r, c + r, c + r), fill=(22, 10, 38, 255))
	d.ellipse((c - r * 0.75, c - r * 0.8, c - r * 0.1, c - r * 0.25), fill=(40, 22, 62, 255))
	pim.alpha_composite(glow, (x - c, y - c))


def creature(cutouts, name, height):
	im = Image.open(os.path.join(cutouts, f"{name}.png")).convert("RGBA")
	scale = height / im.height
	return im.resize((max(1, round(im.width * scale)), height), Image.LANCZOS)


def paint(cutouts):
	pages = {}
	for ch in CHAPTERS:
		page = pages.get(ch["page"]) or original(ch["page"])
		if "slot" in ch:
			page = erase(page, ch["slot"], banner=ch.get("banner"))
		if "remove" in ch:
			page = erase(page, ch["remove"], grow=4, what="decoration")
		pim = page.convert("RGBA")
		cx, cy = ch["centre"]
		if "moon" in ch:
			black_moon(pim, *ch["moon"])
		island = cut_island(*ch["island"])
		if ch.get("island_scale"):
			k = ch["island_scale"]
			island = island.resize((round(island.width * k), round(island.height * k)), Image.LANCZOS)
		pim.alpha_composite(island, (cx - island.width // 2, cy - island.height // 2))
		for name, height, dx, dy in sorted(ch["creatures"], key=lambda c: c[3]):
			im = creature(cutouts, name, height)
			pim.alpha_composite(im, (cx + dx - im.width // 2, cy + dy - im.height))
		pages[ch["page"]] = pim.convert("RGB")
	for n, im in pages.items():
		path = os.path.join(ROOT, PAGES.format(n))
		im.save(path, "JPEG", quality=92, subsampling=0)
		print(path)


if __name__ == "__main__":
	folder = sys.argv[1]
	if "--render" in sys.argv[2:]:
		from render_creature import render
		os.makedirs(folder, exist_ok=True)
		for name, (scale, x, y, symbol) in RENDER.items():
			if not render(name, os.path.join(folder, f"{name}.png"), scale, x, y, symbol):
				sys.exit(1)
	paint(folder)
