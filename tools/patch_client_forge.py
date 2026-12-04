"""Hell's Forge island window in the game client: each item card shows its own picture and buttons.

1. PopupIslandForge fills the cards item1..item6 and loads their pictures
   externalized/IslandForge/<n>.jpg with a counter n that follows the iteration order of
   CollectGameManager.items, a Dictionary, in init, updateProgress and onEnterFrame. Flash went
   through it in the order of the item ids; Ruffle does not (4, 5, 6, 1, 2, 3), so the card
   "Skull" showed the copper ore, "Copper" the skull, and the "Forge" button sat under the iron
   ore. The card number now comes from the item id (1 copper, 2 fang, 3 iron, 4 skull, 5 horn,
   6 hammer: the order of the pictures and of the cards).
2. A card with no action button gets its buy button moved up into the free row, even when the
   item has a cooldown (the fang): its buy button covered the skull card below.
3. When an item cooldown ends, the buy button comes back (it stayed hidden until the window was
   opened again).

Only SocialEmpires 1.4.07 has the island (0.9.26b has none).

Usage: python tools/patch_client_forge.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_forge.py --check <file.swf>
"""
import re
import struct
import sys
import zlib

from patch_client_lands import Abc, abc_offset, assemble, detour, patch_swf, read_swf, tags, u30_bytes

EXTRA_STACK = 3
CARDS = 4


def card_codes(abc_bytes, abc):
	"""(regex of the init loop head, regex of the two other card lookups, id multiname) or None.

	init: `getscopeobject 1; getlocal 4; getlocal3; nextvalue; coerce CollectGameItem;
	setslot <item>`, then `getlocal0; pushstring 'item'; getscopeobject 1; getslot <n>; add`.
	updateProgress and onEnterFrame: `nextvalue; coerce CollectGameItem; setlocal <item>`, then
	`getlocal0; pushstring 'item'; getlocal <n>; add; callproperty getChildByName 1`."""
	items = abc.mn("CollectGameItem")
	ids = abc.mn("id")
	if len(items) != 1 or not ids:
		return None
	id_ = max(ids, key=lambda m: abc_bytes.count(b"\x66" + m))
	string = rb"\x2c[\x80-\xff]{0,3}[\x00-\x7f]"
	init = re.compile(
		re.escape(b"\x65\x01\x62\x04\xd3\x23\x80" + items[0]) + rb"\x6d([\x01-\x7f])"
		+ rb"\x65\x01\xd0" + string + rb"\x65\x01\x6c([\x01-\x7f])\xa0", re.DOTALL)
	lookup = re.compile(
		re.escape(b"\x23\x80" + items[0]) + rb"([\xd4-\xd7]|\x63[\x04-\x7f])"
		+ rb"(\xd0" + string + rb"(?:[\xd0-\xd3]|\x62[\x04-\x7f])\xa0\x46[\x80-\xff]{0,3}[\x00-\x7f]\x01)",
		re.DOTALL)
	return init, lookup, id_


def layout_code(abc_bytes, abc):
	"""(original, patched) `item.cooldown == 0` of init's `if (!item.action && item.cooldown == 0)`, or None.

	A card with no action button moves its buy button up into the free row, but only when the
	item has no cooldown: the fang (troll kills, 5 minutes of cooldown) kept its buy button
	over the skull card below. The test becomes `if (!item.action)`; while the cooldown runs,
	onEnterFrame shows the timer and the speed-up button in place of the buy button."""
	for m in abc.mn("cooldown"):
		old = b"\x66" + m + b"\x24\x00\xab\x12"  # getproperty cooldown; pushbyte 0; equals; iffalse
		if abc_bytes.count(old) == 1:
			return old, b"\x66" + m + b"\x29\x26\x02\x12"  # ...; pop; pushtrue; nop; iffalse
	return None


def buy_back_code(abc_bytes, abc):
	"""(pattern, length of the region at its start, new code) for the end of a cooldown in onEnterFrame, or None.

	While an item cooldown runs (the fang: 5 minutes after each one found), onEnterFrame hides
	the buy button and shows the speed-up button; when it ends, it hides the timer and the
	speed-up button but never shows the buy button again, until the window is opened again.
	The region is `card.cooldown.visible = false` (card: local 5, item: local 4); before it, if
	the speed-up button is still shown, the buy button comes back for an item not complete."""
	def first(name, fmt):
		found = [m for m in abc.mn(name) if abc_bytes.count(fmt(m)) >= 1]
		return found[0] if found else None
	visible = first("visible", lambda m: b"\x27\x61" + m)
	if visible is None:
		return None
	hide = lambda m: b"\x62\x05\x66" + m + b"\x27\x61" + visible
	cooldown = speedup = None
	for c in abc.mn("cooldown"):
		for sp in abc.mn("btnSpeedup"):
			if abc_bytes.count(hide(c) + hide(sp)) == 1:
				cooldown, speedup = c, sp
	buy = first("btnBuy", hide)
	amount = first("amount", lambda m: b"\x62\x04\x66" + m + b"\x62\x04\x66")
	required = None
	if amount:
		required = first("required", lambda m: b"\x62\x04\x66" + amount + b"\x62\x04\x66" + m + b"\xad")
	if None in (cooldown, speedup, buy, amount, required):
		return None
	region = hide(cooldown)
	code, labels = assemble([
		region,
		b"\x62\x05\x66" + speedup + b"\x66" + visible, (0x12, "shown"),  # if (card.btnSpeedup.visible)
		b"\x62\x05\x66" + buy,  # card.btnBuy.visible = item.amount < item.required
		b"\x62\x04\x66" + amount + b"\x62\x04\x66" + required + b"\xad\x61" + visible,
		("label", "shown"),
	])
	if abc_bytes.count(region + hide(speedup)) != 1:
		return None
	return region + hide(speedup), len(region), code


def patch_abc(abc_bytes):
	abc = Abc(abc_bytes)
	found = card_codes(abc_bytes, abc)
	layout = layout_code(abc_bytes, abc)
	if found is None or layout is None:
		return abc_bytes, {"cards": 0}
	buy_back = buy_back_code(abc_bytes, abc)
	if buy_back is None:
		return abc_bytes, {"cards": 0}
	abc_bytes = abc_bytes.replace(*layout)
	init, lookup, id_ = found
	item_mn = abc.mn("CollectGameItem")[0]
	out = bytearray()
	last = 0
	count = 0
	for start, end, method, max_stack, local_count, init_scope, max_scope, code_start, code_len in abc.bodies:
		code = bytearray(abc_bytes[code_start:code_start + code_len])
		appended = bytearray()
		changed = 0
		m = init.search(code)
		if m:
			# the card number (a slot) becomes item.id at the start of each turn
			item_slot, card_slot = m.group(1), m.group(2)
			head = 9 + len(item_mn)  # getscopeobject 1 .. setslot <item>
			new_code = bytes(code[m.start():m.start() + head])
			new_code += b"\x65\x01\x65\x01\x6c" + item_slot + b"\x66" + id_ + b"\x6d" + card_slot
			detour(code, appended, m.start(), m.start() + head, new_code)
			changed += 1
		for m in reversed(list(lookup.finditer(code))):
			# getChildByName("item" + n) -> getChildByName("item" + item.id)
			setter = m.group(1)
			getter = bytes([setter[0] - 4]) if len(setter) == 1 else b"\x62" + setter[1:]
			call = m.group(2)
			counter = re.match(rb"\xd0\x2c[\x80-\xff]{0,3}[\x00-\x7f]", call).end()
			getchild = call[call.index(b"\xa0\x46", counter) + 1:]
			new_code = call[:counter] + getter + b"\x66" + id_ + b"\xa0" + getchild
			# never taken: getlocal0 stands for the card
			detour(code, appended, m.start(2), m.end(2), new_code, dead_path=b"\xd0")
			changed += 1
		pattern, size, new_code = buy_back
		at = code.find(pattern)
		if at >= 0:
			detour(code, appended, at, at + size, new_code)
			changed += 1
		if not changed:
			continue
		body = bytes(code + appended)
		out += abc_bytes[last:start]
		out += u30_bytes(method) + u30_bytes(max_stack + EXTRA_STACK) + u30_bytes(local_count)
		out += u30_bytes(init_scope) + u30_bytes(max_scope) + u30_bytes(len(body)) + body
		out += abc_bytes[code_start + code_len:end]
		last = end
		count += changed
	out += abc_bytes[last:]
	return bytes(out), {"cards": count, "layout": 1}


def state(body):
	"""'patched', 'original' or None (no Hell's Forge window) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if b"PopupIslandForge" not in abc_bytes:
				return None
			found = card_codes(abc_bytes, Abc(abc_bytes))
			if found is None:
				return None
			init, lookup, id_ = found
			abc = Abc(abc_bytes)
			if init.search(abc_bytes) or lookup.search(abc_bytes) or layout_code(abc_bytes, abc) \
					or buy_back_code(abc_bytes, abc):
				return "original"
			return "patched"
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
		print(f"{src}: no Hell's Forge window, not written")
		return 1
	new_body, report = patch_swf(body, patch_abc)
	if report != {"cards": CARDS, "layout": 1}:
		print(f"{src}: not written: {report}")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: Hell's Forge cards fixed")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
