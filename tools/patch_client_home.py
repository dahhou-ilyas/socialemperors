"""Back home, the game client shows the event keys and the Hell's Forge horns earned meanwhile.

The keys of the event dragons (the Easter Dragon, the Ivory Challenge, the Night Forge) and the
horns of the Hell's Forge island are read from privateState.viralOffers, which the client only
read at start-up (Base.loadPlayerInfoSuccess). A rival lord beaten in PVP fills one key on the
server (rivals.rival_trophy), but back home the window still showed the old keys until the game
was reloaded. Base.loadMapHandler, which loads the player's own village again (game mode NORMAL),
now also gives viralOffers to SpecialDayOfferManager and the collect game to CollectGameManager,
the same calls as at start-up.

Only SocialEmpires 1.4.07 has these windows (0.9.26b has no event window).

Usage: python tools/patch_client_home.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_home.py --check <file.swf>
"""
import re
import struct
import sys
import zlib

from patch_client_lands import Abc, abc_offset, detour, patch_swf, read_swf, tags, u30_bytes

EXTRA_STACK = 1
U30 = rb"(?:[\x80-\xff]{0,4}[\x00-\x7f])"
NAME = b"(" + U30 + b")"

# Base.loadPlayerInfoSuccess (info: getscopeobject 1; getslot 4):
#   SpecialDayOfferManager.api.setPlayerInfo(info.privateState.viralOffers)
#   CollectGameManager.api.initIslandPlayerData(info.privateState.collectGame,
#       info.privateState.collectGameGivenPrizes)  (with a jump before the call)
START_UP = re.compile(
	rb"\x60" + NAME + rb"\x66" + NAME + rb"\x65\x01\x6c\x04\x66" + NAME + rb"\x66" + NAME
	+ rb"\x4f" + NAME + rb"\x01\x60" + NAME + rb"\x66" + NAME + rb"\x65\x01\x6c\x04\x66" + U30
	+ rb"\x66" + NAME + rb"\x65\x01\x6c\x04\x66" + U30 + rb"\x66" + NAME
	+ rb".{0,40}?\x4f" + NAME + rb"\x02", re.DOTALL)
# Base.loadMapHandler, game mode NORMAL (info: getlocal 4):
#   ShieldManager.api.setPlayerShieldState(info.privateState.shieldEndTime, ...shieldCooldown, ...purchasedShields)
SHIELDS = re.compile(
	rb"\x60" + U30 + rb"\x66" + U30 + (rb"\x62\x04\x66" + U30 + rb"\x66" + U30) * 3
	+ rb"\x4f" + U30 + rb"\x03", re.DOTALL)


def home_code(abc_bytes, abc):
	"""(region at the end of the shield call of loadMapHandler, new code) or None."""
	found = START_UP.findall(abc_bytes)
	if len(found) != 1:
		return None
	offers, api, state, viral, set_info, collect, collect_api, game, prizes, init_island = found[0]
	# once patched, the shield call is in the appended code, followed by the new calls
	shields = [m for m in SHIELDS.finditer(abc_bytes)
		if not abc_bytes.startswith(b"\x60" + offers, m.end())]
	if len(shields) != 1:
		return None
	names = {"SpecialDayOfferManager": offers, "privateState": state, "viralOffers": viral,
		"setPlayerInfo": set_info, "CollectGameManager": collect, "collectGame": game,
		"collectGameGivenPrizes": prizes, "initIslandPlayerData": init_island}
	if any(m not in abc.mn(name) for name, m in names.items()):
		return None
	region = shields[0].group(0)
	info_state = b"\x62\x04\x66" + state
	new_code = (region
		+ b"\x60" + offers + b"\x66" + api + info_state + b"\x66" + viral + b"\x4f" + set_info + b"\x01"
		+ b"\x60" + collect + b"\x66" + collect_api + info_state + b"\x66" + game
		+ info_state + b"\x66" + prizes + b"\x4f" + init_island + b"\x02")
	return region, new_code


def patch_abc(abc_bytes):
	abc = Abc(abc_bytes)
	found = home_code(abc_bytes, abc)
	if found is None:
		return abc_bytes, {"home": 0}
	region, new_code = found
	out = bytearray()
	last = 0
	count = 0
	for start, end, method, max_stack, local_count, init_scope, max_scope, code_start, code_len in abc.bodies:
		code = bytearray(abc_bytes[code_start:code_start + code_len])
		at = code.find(region)
		if at < 0:
			continue
		appended = bytearray()
		detour(code, appended, at, at + len(region), new_code)
		body = bytes(code + appended)
		out += abc_bytes[last:start]
		out += u30_bytes(method) + u30_bytes(max_stack + EXTRA_STACK) + u30_bytes(local_count)
		out += u30_bytes(init_scope) + u30_bytes(max_scope) + u30_bytes(len(body)) + body
		out += abc_bytes[code_start + code_len:end]
		last = end
		count += 1
	out += abc_bytes[last:]
	return bytes(out), {"home": count}


def state(body):
	"""'patched', 'original' or None (no event windows) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if b"SpecialDayOfferManager" not in abc_bytes or START_UP.search(abc_bytes) is None:
				return None
			return "original" if home_code(abc_bytes, Abc(abc_bytes)) else "patched"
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
		print(f"{src}: no event windows, not written")
		return 1
	new_body, report = patch_swf(body, patch_abc)
	if report != {"home": 1}:
		print(f"{src}: not written: {report}")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: event keys refreshed back home")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
