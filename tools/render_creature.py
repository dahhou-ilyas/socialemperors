"""Renders a picture of a creature (PNG with alpha) from its sprite, with Ruffle in Chromium.

The sprite of a unit (assets/buildingsprites/<img_name>.swf) is made of parts of the body put
together by its animations: there is no picture of the whole creature in it. This tool writes a
stage SWF that shows the creature twice, side by side, on black and on white (the same symbol
placed twice in the same frame: both play the same frame), plays it in Ruffle
(templates/ruffle) in a headless Chromium (Playwright, from Node) and takes a screenshot. The
alpha of each pixel comes from the two backgrounds:

    alpha = 1 - (on white - on black) / 255,  colour = on black / alpha

The shadow of the unit stays in the picture, half transparent.

Usage: python tools/render_creature.py <img_name> <out.png> [--scale S] [--x X] [--y Y] [--symbol ID]
  --scale: size of the creature (1 = as in the game at the closest zoom)
  --x, --y: where its feet are on the stage (600x700 for each background)
  --symbol: id of another DefineSprite of the file to show (an animation of one direction)
Needs Node with the playwright package and its Chromium (npm i playwright; npx playwright install chromium).
"""
import argparse
import functools
import http.server
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch_client_lands import read_swf, tags  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1200, 700  # stage: black on the left half, white on the right half

PAGE = """<!doctype html><html><body style="margin:0;background:#000">
<script src="ruffle/ruffle.js"></script><div id="c"></div><script>
window.addEventListener('load', () => {
  const p = window.RufflePlayer.newest().createPlayer();
  p.style.width = '%dpx'; p.style.height = '%dpx';
  document.getElementById('c').appendChild(p);
  p.load({url: 'stage.swf', splashScreen: false, autoplay: 'on', unmuteOverlay: 'hidden', letterbox: 'off', quality: 'best'});
});
</script></body></html>""" % (W, H)

SHOOT = """
const { chromium } = require('playwright');
(async () => {
  const [url, out, wait] = process.argv.slice(1);
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await b.newPage({ viewport: { width: %d, height: %d } });
  await p.goto(url);
  await p.waitForTimeout(+wait);
  await p.screenshot({ path: out });
  await b.close();
})();
""" % (W, H)


class Bits:
	def __init__(self):
		self.bits = []

	def ub(self, v, n):
		self.bits += [(v >> (n - 1 - i)) & 1 for i in range(n)]

	def sb(self, v, n):
		self.ub(v & ((1 << n) - 1), n)

	def bytes(self):
		b = self.bits + [0] * (-len(self.bits) % 8)
		return bytes(int("".join(map(str, b[i:i + 8])), 2) for i in range(0, len(b), 8))


def nbits(*vals):
	return max(max(abs(v).bit_length() + 1 for v in vals), 1)


def rect(x0, x1, y0, y1):
	b = Bits()
	n = nbits(x0, x1, y0, y1)
	b.ub(n, 5)
	for v in (x0, x1, y0, y1):
		b.sb(v, n)
	return b.bytes()


def matrix(scale, tx, ty):
	m = Bits()
	sc = int(scale * 65536)
	m.ub(1, 1)
	n = nbits(sc)
	m.ub(n, 5)
	m.sb(sc, n)
	m.sb(sc, n)
	m.ub(0, 1)
	n = nbits(tx, ty)
	m.ub(n, 5)
	m.sb(tx, n)
	m.sb(ty, n)
	return m.bytes()


def tag(code, payload):
	return struct.pack("<HI", (code << 6) | 0x3F, len(payload)) + payload


def white_rect(shape_id, x0, x1, h):
	"""DefineShape: a white rectangle (twips)."""
	s = Bits()
	s.ub(0b000101, 6)  # style change record: fill style 1, move to
	n = nbits(x0, 0)
	s.ub(n, 5)
	s.sb(x0, n)
	s.sb(0, n)
	s.ub(1, 1)  # fill style 1
	for dx, dy in ((x1 - x0, 0), (0, h), (x0 - x1, 0), (0, -h)):
		n = nbits(dx, dy)
		s.ub(1, 1)
		s.ub(1, 1)
		s.ub(n - 2, 4)
		s.ub(0, 1)  # vertical or horizontal line
		s.ub(1 if dy else 0, 1)
		s.sb(dx or dy, n)
	s.ub(0, 6)  # end of the shape
	return struct.pack("<H", shape_id) + rect(x0, x1, 0, h) + bytes([1, 0x00, 255, 255, 255, 0, 0x10]) + s.bytes()


def stage(sprite, scale, x, y, symbol=None):
	ver, body = read_swf(sprite)
	nb = body[0] >> 3
	rect_len = (5 + nb * 4 + 7) // 8
	out = bytearray(rect(0, W * 20, 0, H * 20) + body[rect_len:rect_len + 4])
	half = W // 2
	for code, _, s, e in tags(body):
		if code is None:
			continue
		p = body[s:e]
		if code == 9:  # background: black
			p = b"\0\0\0"
		elif code == 26:  # the place of the creature on the main timeline
			cid = symbol or struct.unpack_from("<H", p, 3)[0]
			# the creature first (its code looks for it as the first child of the stage),
			# then the white half, then the creature again
			out += tag(26, bytes([0x06]) + struct.pack("<HH", 1, cid) + matrix(scale, x * 20, y * 20))
			out += tag(2, white_rect(60000, half * 20, W * 20, H * 20))
			out += tag(26, bytes([0x02]) + struct.pack("<HH", 2, 60000))
			out += tag(26, bytes([0x06]) + struct.pack("<HH", 3, cid) + matrix(scale, (half + x) * 20, y * 20))
			continue
		out += tag(code, p)
	return b"FWS" + bytes([ver]) + struct.pack("<I", len(out) + 8) + bytes(out)


def cut(shot):
	im = np.asarray(Image.open(shot).convert("RGB")).astype(np.float32)
	half = W // 2
	black, white = im[:, :half], im[:, half:half * 2]
	a = np.clip(1 - (white - black).mean(axis=2) / 255.0, 0, 1)
	a[a < 0.03] = 0
	rgb = np.where(a[..., None] > 0.004, black / np.maximum(a[..., None], 0.004), 0)
	out = Image.fromarray(np.dstack([np.clip(rgb, 0, 255), a * 255]).astype(np.uint8), "RGBA")
	box = out.getbbox()
	return out.crop(box) if box else None


class Quiet(http.server.SimpleHTTPRequestHandler):
	def log_message(self, *args):
		pass


def render(img_name, out, scale=1.0, x=300, y=560, symbol=None, tries=4, swf=None):
	"""swf: the file of the sprite (default: assets/buildingsprites/<img_name>.swf)."""
	work = tempfile.mkdtemp()
	try:
		shutil.copytree(os.path.join(ROOT, "templates", "ruffle"), os.path.join(work, "ruffle"))
		with open(os.path.join(work, "stage.swf"), "wb") as f:
			f.write(stage(swf or os.path.join(ROOT, "assets", "buildingsprites", f"{img_name}.swf"), scale, x, y, symbol))
		with open(os.path.join(work, "index.html"), "w") as f:
			f.write(PAGE)
		handler = functools.partial(Quiet, directory=work)
		server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
		threading.Thread(target=server.serve_forever, daemon=True).start()
		url = f"http://127.0.0.1:{server.server_address[1]}/index.html"
		shot = os.path.join(work, "shot.png")
		try:
			for _ in range(tries):  # Ruffle sometimes shows nothing: try again
				subprocess.run(["node", "-e", SHOOT, url, shot, "8000"], check=True)
				im = cut(shot)
				if im and im.size != (W // 2, H):
					im.save(out)
					print(f"{out}: {im.size[0]}x{im.size[1]}")
					return True
		finally:
			server.shutdown()
		print(f"{img_name}: nothing rendered")
		return False
	finally:
		shutil.rmtree(work, ignore_errors=True)


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument("img_name")
	ap.add_argument("out")
	ap.add_argument("--scale", type=float, default=1.0)
	ap.add_argument("--x", type=int, default=300)
	ap.add_argument("--y", type=int, default=560)
	ap.add_argument("--symbol", type=int)
	a = ap.parse_args()
	sys.exit(0 if render(a.img_name, a.out, a.scale, a.x, a.y, a.symbol) else 1)


if __name__ == "__main__":
	main()
