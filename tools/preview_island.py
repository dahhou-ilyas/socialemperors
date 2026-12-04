"""Picture of the ground of a quest: the 5 x 5 big tiles of a ground sprite, as the game shows them.

The ground of a quest (tools/patch_client_shores.py) is made of 25 big tiles, each one a frame
of the ground sprite (assets/buildingsprites/terreno*.swf): 3 inside, 5 sea, 6-9 shores,
10-13 corners. This tool writes a stage SWF that places, for each big tile, the shapes of its
frame (read in the timeline of the sprite), on the blue of the sea of the quests
(Config.BG_COLOR_BLUE), plays it in Ruffle (templates/ruffle) in a headless Chromium and saves
a screenshot: to see a new ground (tools/make_shores.py) without starting a battle.

Usage: python tools/preview_island.py <ground: terrenodesierto> <tiles: coast or 25 frames, comma-separated> <out.png>
Needs Node with the playwright package and its Chromium.
"""
import functools
import http.server
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch_client_lands import read_swf, tags  # noqa: E402
from render_creature import Bits, Quiet, nbits, rect, tag  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1400, 800
SEA = (46, 148, 230)  # Config.BG_COLOR_BLUE
TILE_W, TILE_H = 2160, 1080  # a big tile (pixels)
SCALE = float(os.environ.get("PREVIEW_SCALE", 0.115))

SHAPES = {"coast": [10, 6, 6, 6, 11, 8, 3, 3, 3, 9, 8, 3, 3, 3, 9, 8, 3, 3, 3, 9, 12, 7, 7, 7, 13]}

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
  const [url, out] = process.argv.slice(1);
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await b.newPage({ viewport: { width: %d, height: %d } });
  await p.goto(url);
  await p.waitForTimeout(6000);
  await p.screenshot({ path: out });
  await b.close();
})();
""" % (W, H)


class Reader:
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


def read_matrix(data, pos):
	"""(a, b, c, d, tx, ty) of a MATRIX (twips for the translation)."""
	r = Reader(data, pos)
	a = d = 1.0
	b = c = 0.0
	if r.ub(1):
		n = r.ub(5)
		a, d = r.sb(n) / 65536, r.sb(n) / 65536
	if r.ub(1):
		n = r.ub(5)
		b, c = r.sb(n) / 65536, r.sb(n) / 65536
	n = r.ub(5)
	tx, ty = r.sb(n), r.sb(n)
	return a, b, c, d, tx, ty


def write_matrix(a, b, c, d, tx, ty):
	m = Bits()
	m.ub(1, 1)
	sa, sd = int(a * 65536), int(d * 65536)
	n = nbits(sa, sd)
	m.ub(n, 5)
	m.sb(sa, n)
	m.sb(sd, n)
	sb_, sc = int(b * 65536), int(c * 65536)
	if sb_ or sc:
		m.ub(1, 1)
		n = nbits(sb_, sc)
		m.ub(n, 5)
		m.sb(sb_, n)
		m.sb(sc, n)
	else:
		m.ub(0, 1)
	tx, ty = int(tx), int(ty)
	n = nbits(tx, ty)
	m.ub(n, 5)
	m.sb(tx, n)
	m.sb(ty, n)
	return m.bytes()


def sub_tags(data, pos):
	while pos < len(data):
		head = struct.unpack_from("<H", data, pos)[0]
		code, length, h = head >> 6, head & 0x3F, 2
		if length == 0x3F:
			length, h = struct.unpack_from("<I", data, pos + 2)[0], 6
		yield code, data[pos + h:pos + h + length]
		pos += h + length
		if code == 0:
			break


def frames(body):
	"""[{depth: (character, matrix)} per frame] of the sprite with the most frames."""
	best = []
	for code, _, s, e in tags(body):
		if code != 39:
			continue
		p = body[s:e]
		out, disp = [], {}
		for c, d in sub_tags(p, 4):
			if c in (26, 70):
				flags = d[0]
				pos = 4 if c == 70 else 3
				depth = struct.unpack_from("<H", d, 1)[0]
				old = disp.get(depth, (None, (1, 0, 0, 1, 0, 0)))
				cid, mat = old
				if flags & 2:
					cid = struct.unpack_from("<H", d, pos)[0]
					pos += 2
				if flags & 4:
					mat = read_matrix(d, pos)
				elif flags & 2 and not flags & 1:
					mat = (1, 0, 0, 1, 0, 0)
				disp[depth] = (cid, mat)
			elif c == 28:
				disp.pop(struct.unpack_from("<H", d, 0)[0], None)
			elif c == 1:
				out.append(dict(disp))
		if len(out) > len(best):
			best = out
	return best


def stage(ground, tiles):
	ver, body = read_swf(os.path.join(ROOT, "assets", "buildingsprites", f"{ground}.swf"))
	nb = body[0] >> 3
	rect_len = (5 + nb * 4 + 7) // 8
	out = bytearray(rect(0, W * 20, 0, H * 20) + body[rect_len:rect_len + 4])
	out += tag(9, bytes(SEA))
	for code, _, s, e in tags(body):
		if code in (None, 0, 1, 9, 26, 70, 76, 82, 72, 69):
			continue
		out += tag(code, body[s:e])
	timeline = frames(body)
	depth = 1
	# the big tiles shown (frame > 0) are centred on the stage
	shown = [divmod(i, 5) for i, t in enumerate(tiles) if t]
	cx = sum(c - r for r, c in shown) / len(shown) * TILE_W / 2
	cy = sum(c + r for r, c in shown) / len(shown) * TILE_H / 2
	x0, y0 = W / 2 - SCALE * (cx + TILE_W / 2), H / 2 - SCALE * (cy + TILE_H / 2)
	for i, frame in enumerate(tiles):
		row, col = divmod(i, 5)
		ox = x0 + (col - row) * TILE_W / 2 * SCALE
		oy = y0 + (col + row) * TILE_H / 2 * SCALE
		if not 1 <= frame <= len(timeline):
			continue
		for _, (cid, (a, b, c, d, tx, ty)) in sorted(timeline[frame - 1].items()):
			if cid is None:
				continue
			m = write_matrix(a * SCALE, b * SCALE, c * SCALE, d * SCALE, tx * SCALE + ox * 20, ty * SCALE + oy * 20)
			out += tag(26, bytes([0x06]) + struct.pack("<HH", depth, cid) + m)
			depth += 1
	out += tag(1, b"") + tag(0, b"")
	return b"FWS" + bytes([ver]) + struct.pack("<I", len(out) + 8) + bytes(out)


def render(ground, tiles, out_path):
	work = tempfile.mkdtemp()
	try:
		shutil.copytree(os.path.join(ROOT, "templates", "ruffle"), os.path.join(work, "ruffle"))
		with open(os.path.join(work, "stage.swf"), "wb") as f:
			f.write(stage(ground, tiles))
		with open(os.path.join(work, "index.html"), "w") as f:
			f.write(PAGE)
		server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=work))
		threading.Thread(target=server.serve_forever, daemon=True).start()
		try:
			subprocess.run(["node", "-e", SHOOT, f"http://127.0.0.1:{server.server_address[1]}/index.html",
				os.path.abspath(out_path)], check=True)
		finally:
			server.shutdown()
		print(out_path)
	finally:
		shutil.rmtree(work, ignore_errors=True)


def main(argv):
	if len(argv) != 3:
		print(__doc__)
		return 2
	tiles = SHAPES.get(argv[1]) or [int(t) for t in argv[1].split(",")]
	render(argv[0], tiles, argv[2])
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
