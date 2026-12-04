"""Writes the maps of the islands of the Black Moon Eclipse (config/content/saga_eclipse.json).

A quest map is a village save (villages/quests/<quest id>.save.json): its buildings and units
are the enemies (QuestIslaHardGeneric: every enemy must be killed), its decorations stay
neutral. Each map is a walled fortress in the centre plot (13) with the creatures of the saga,
open towards the east, where the player lands (getInitTile of the hardcore islands: 90,50;
90,90 on the clouds of the last chapter).

The layout is drawn with a fixed seed: running the tool again writes the same maps.

Usage: python tools/make_saga_maps.py
"""
import copy
import json
import os
import random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUESTS = os.path.join(ROOT, "villages", "quests")
TEMPLATE = "100000043"  # a hardcore island: its save gives the fields of a quest map

# item ids
DARK_ORC_WALL, DARK_ORC_TOWER, DARK_ORC_HOUSE, DARK_ORC_BANNER = 1442, 1443, 1445, 1439
INFERNAL_WALL, INFERNAL_TOWER, INFERNAL_SCULPTURE, BLACK_CASTLE = 473, 474, 483, 472
ICE_TOWER, STONE_WALL = 384, 196
WITCH_BARRACKS, DARK_BARRACKS, GHOST_DECO = 1243, 1312, 1248
RUINS, SKULLS, SKULL_STATUE, HORROR_TREE, PURPLE_TREE, PURPLE_FLOWERS, STONE = 1271, 114, 277, 107, 104, 64, 260
FROZEN_MAMMOTH, YETI_CAVE, CHAINED_ICE_GOLEM = 180, 492, 3073
CHAINED_SHADOW_GOD, CHAINED_BAHAMUT, SKULL_AMULET = 3087, 1392, 1438
# creatures
GOLEM, WOLF, NYXARA, COLOSSUS, DRAGON, QUEEN = 6301, 6302, 6303, 6304, 6305, 6307
WITCH, GHOST, WEREWOLF = 731, 821, 735  # Black Witch, Necro Ghost, Werewolf

SIZES = {
	DARK_ORC_WALL: 1, DARK_ORC_TOWER: 1, DARK_ORC_HOUSE: 2, DARK_ORC_BANNER: 1,
	INFERNAL_WALL: 1, INFERNAL_TOWER: 1, INFERNAL_SCULPTURE: 2, BLACK_CASTLE: 4,
	ICE_TOWER: 1, STONE_WALL: 1, WITCH_BARRACKS: 3, DARK_BARRACKS: 3, GHOST_DECO: 2,
	RUINS: 2, SKULLS: 1, SKULL_STATUE: 1, HORROR_TREE: 1, PURPLE_TREE: 1, PURPLE_FLOWERS: 1, STONE: 1,
	FROZEN_MAMMOTH: 3, YETI_CAVE: 3, CHAINED_ICE_GOLEM: 4, CHAINED_SHADOW_GOD: 4, CHAINED_BAHAMUT: 3,
	SKULL_AMULET: 2,
}

LO, HI = 32, 68  # the fortress (inside the centre plot, 30..70)


class Map:
	def __init__(self, seed):
		self.items = []
		self.used = set()
		self.rng = random.Random(seed)

	def free(self, x, y, size=1):
		return all((x + i, y + j) not in self.used for i in range(size) for j in range(size))

	def put(self, item, x, y, size=None):
		size = SIZES.get(item, 1) if size is None else size
		if not self.free(x, y, size):
			return False
		for i in range(size):
			for j in range(size):
				self.used.add((x + i, y + j))
		self.items.append([item, x, y, 0])
		return True

	def walls(self, wall, tower, gate=(46, 54)):
		"""A square wall with towers at the corners and every 9 tiles, open on the east (x = HI)."""
		for t in range(LO, HI + 1):
			for x, y in ((t, LO), (t, HI), (LO, t), (HI, t)):
				if x == HI and gate[0] <= y <= gate[1]:
					continue
				corner = (t - LO) % 9 == 0
				self.put(tower if corner else wall, x, y)
		for y in (gate[0] - 1, gate[1] + 1):
			self.used.discard((HI, y))
			self.items = [i for i in self.items if (i[1], i[2]) != (HI, y)]
			self.put(tower, HI, y)

	def scatter(self, choices, count, area, size=1, tries=4000):
		x0, y0, x1, y1 = area
		placed = 0
		for _ in range(tries):
			if placed >= count:
				break
			x = self.rng.randint(x0, x1 - size)
			y = self.rng.randint(y0, y1 - size)
			if self.put(self.rng.choice(choices), x, y, size):
				placed += 1
		return placed

	def outside(self, choices, count):
		"""Decorations around the fortress (not on the landing side: x > 80, 35 < y < 65)."""
		placed = 0
		for _ in range(count * 20):
			if placed >= count:
				break
			x, y = self.rng.randint(12, 90), self.rng.randint(12, 90)
			if LO - 2 <= x <= HI + 2 and LO - 2 <= y <= HI + 2:
				continue
			if x > 74 and 30 < y < 70:
				continue
			if self.put(self.rng.choice(choices), x, y):
				placed += 1

	def group(self, unit, count, x, y, cols=4, step=2):
		for k in range(count):
			gx, gy = x + (k % cols) * step, y + (k // cols) * step
			if not self.put(unit, gx, gy, 1):
				# next free tile around
				for dx in range(-2, 3):
					if self.put(unit, gx + dx, gy + 1, 1):
						break


def chapter1():
	m = Map("eclipse-1")
	m.walls(DARK_ORC_WALL, DARK_ORC_TOWER)
	m.put(WITCH_BARRACKS, 36, 36)
	m.put(WITCH_BARRACKS, 36, 61)
	m.put(DARK_BARRACKS, 42, 48)
	for x, y in ((50, 35), (55, 35), (60, 35), (50, 63), (55, 63), (60, 63)):
		m.put(DARK_ORC_HOUSE, x, y)
	m.put(RUINS, 47, 44)
	m.put(RUINS, 47, 55)
	m.put(SKULL_STATUE, 52, 50)
	m.put(DARK_ORC_BANNER, 66, 45)
	m.put(DARK_ORC_BANNER, 66, 55)
	# the outpost: golems at the gate, wolves and witches inside
	m.group(GOLEM, 6, 62, 47, cols=2, step=2)
	m.group(WOLF, 6, 55, 42, cols=3)
	m.group(WOLF, 4, 55, 56, cols=2)
	m.group(WITCH, 6, 38, 41, cols=3)
	m.group(GHOST, 4, 38, 56, cols=2)
	m.group(WEREWOLF, 3, 47, 50, cols=3)
	m.group(GOLEM, 4, 50, 46, cols=2)
	m.scatter([SKULLS, PURPLE_FLOWERS, HORROR_TREE], 14, (LO + 1, LO + 1, HI, HI))
	m.outside([HORROR_TREE, PURPLE_TREE, PURPLE_TREE, STONE, SKULLS], 220)
	return m


def chapter2():
	m = Map("eclipse-2")
	m.walls(STONE_WALL, ICE_TOWER)
	m.put(CHAINED_ICE_GOLEM, 40, 48)  # the prison of the Silver Moon Werewolf
	m.put(YETI_CAVE, 35, 35)
	m.put(YETI_CAVE, 35, 62)
	m.put(FROZEN_MAMMOTH, 56, 35)
	m.put(FROZEN_MAMMOTH, 56, 62)
	m.put(DARK_BARRACKS, 46, 36)
	m.put(DARK_BARRACKS, 46, 61)
	for y in (40, 58):
		m.put(ICE_TOWER, 52, y)
		m.put(ICE_TOWER, 44, y)
	m.group(COLOSSUS, 2, 47, 49, cols=1, step=3)
	m.group(GOLEM, 6, 62, 46, cols=2, step=2)
	m.group(GOLEM, 4, 37, 41, cols=2)
	m.group(WOLF, 6, 54, 43, cols=3)
	m.group(WOLF, 6, 54, 54, cols=3)
	m.group(GHOST, 4, 37, 55, cols=2)
	m.group(WITCH, 6, 60, 39, cols=3)
	m.scatter([STONE, GHOST_DECO], 10, (LO + 1, LO + 1, HI, HI))
	m.outside([STONE, STONE, PURPLE_TREE, HORROR_TREE], 200)
	return m


def chapter3():
	m = Map("eclipse-3")
	m.walls(INFERNAL_WALL, INFERNAL_TOWER)
	m.put(BLACK_CASTLE, 42, 48)  # the throne
	m.put(CHAINED_SHADOW_GOD, 36, 35)
	m.put(CHAINED_BAHAMUT, 36, 62)
	m.put(INFERNAL_SCULPTURE, 50, 36)
	m.put(INFERNAL_SCULPTURE, 50, 62)
	m.put(WITCH_BARRACKS, 58, 35)
	m.put(WITCH_BARRACKS, 58, 61)
	m.put(SKULL_AMULET, 36, 50)
	m.put(NYXARA, 47, 50, 1)
	m.group(DRAGON, 2, 49, 46, cols=1, step=8)
	m.group(COLOSSUS, 2, 60, 47, cols=1, step=5)
	m.group(GOLEM, 6, 64, 46, cols=2, step=2)
	m.group(WOLF, 6, 53, 41, cols=3)
	m.group(WOLF, 4, 53, 56, cols=2)
	m.group(WITCH, 6, 42, 41, cols=3)
	m.group(GHOST, 4, 42, 56, cols=2)
	m.scatter([SKULLS, SKULL_STATUE], 8, (LO + 1, LO + 1, HI, HI))
	m.outside([STONE, SKULLS], 60)
	return m


def chapter4():
	"""The total eclipse: the giant Eclipse Queen in the middle, her last army around her."""
	m = Map("eclipse-4")
	m.walls(DARK_ORC_WALL, DARK_ORC_TOWER)
	m.put(QUEEN, 48, 50, 1)
	for x, y in ((44, 46), (52, 46), (44, 54), (52, 54)):
		m.put(INFERNAL_TOWER, x, y)
	m.put(CHAINED_SHADOW_GOD, 35, 35)
	m.put(CHAINED_BAHAMUT, 35, 62)
	m.put(BLACK_CASTLE, 36, 47)
	m.put(INFERNAL_SCULPTURE, 58, 36)
	m.put(INFERNAL_SCULPTURE, 58, 62)
	m.group(DRAGON, 3, 56, 42, cols=1, step=8)
	m.group(COLOSSUS, 3, 62, 43, cols=1, step=6)
	m.group(GOLEM, 6, 64, 46, cols=2, step=2)
	m.group(WOLF, 6, 50, 40, cols=3)
	m.group(WOLF, 6, 50, 58, cols=3)
	m.group(NYXARA, 2, 46, 44, cols=2, step=4)
	m.group(WITCH, 6, 40, 41, cols=3)
	m.group(GHOST, 6, 40, 57, cols=3)
	m.scatter([SKULLS, SKULL_STATUE, PURPLE_FLOWERS], 12, (LO + 1, LO + 1, HI, HI))
	m.outside([STONE, SKULLS, HORROR_TREE, PURPLE_TREE], 160)
	return m


def write(quest_id, name, m):
	template = json.load(open(os.path.join(QUESTS, f"{TEMPLATE}.save.json"), encoding="utf-8"))
	save = copy.deepcopy(template)
	save["playerInfo"]["pid"] = quest_id
	save["playerInfo"]["name"] = name
	mp = save["maps"][0]
	tail = template["maps"][0]["items"][0][4:]
	mp["items"] = [item + copy.deepcopy(tail) for item in m.items]
	path = os.path.join(QUESTS, f"{quest_id}.save.json")
	with open(path, "w", encoding="utf-8") as f:
		json.dump(save, f, separators=(",", ":"))
	units = sum(1 for i in m.items if i[0] in (GOLEM, WOLF, NYXARA, COLOSSUS, DRAGON, QUEEN, WITCH, GHOST, WEREWOLF))
	print(f"{path}: {len(m.items)} items, {units} units")


def main():
	write("100000101", "Ashmoon Isle", chapter1())
	write("100000102", "Blackfrost Isle", chapter2())
	write("100000103", "Black Moon Throne", chapter3())
	write("100000104", "Total Eclipse", chapter4())


if __name__ == "__main__":
	main()
