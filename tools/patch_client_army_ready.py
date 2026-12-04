"""The line "Your Army is ready to start the battle!" of the popup that opens a quest, translated.

The popup that loads a quest (PopupLoadingQuest) has a text field armyReady shown once the
quest is loaded (onLoaded). The quests of the ship, the zeppelin... write their own line in it
(Language.getLiteral); the others keep the text written in the field itself, in English, in
every language of the game.

onLoaded now begins with

    if (armyReady.text == "Your Army is ready to start the battle!")
        TextFieldUtil.setHTML(armyReady, Language.getLiteral(20036));

20036 is the string POPUP_QUEST_ARMY_READY of config/content/game_texts.json (the English
text), translated by config/lang (fr.json).

Usage: python tools/patch_client_army_ready.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_army_ready.py --check <file.swf>
"""
import struct
import sys
import zlib

from patch_client_isles import _rewrite, add_strings, assemble, class_methods
from patch_client_lands import Abc, abc_offset, patch_swf, read_swf, tags, u30_bytes

CLASS, METHOD = "PopupLoadingQuest", "onLoaded"
DEFAULT = "Your Army is ready to start the battle!"
STRING_ID = 20036


def _most_used(abc_bytes, abc, name, fmt):
	"""The encoded multiname `name` found most often as fmt % mn in the block."""
	found = sorted(((abc_bytes.count(fmt.replace(b"%", m)), m) for m in abc.mn(name)), reverse=True)
	if not found or not found[0][0]:
		raise ValueError(f"multiname {name} not found")
	return found[0][1]


def _body(abc_bytes, abc):
	method = class_methods(abc_bytes).get((CLASS, METHOD))
	body = next((b for b in abc.bodies if b[2] == method), None)
	if body is None:
		raise ValueError(f"{CLASS}.{METHOD} not found")
	code = abc_bytes[body[7]:body[7] + body[8]]
	if not code.startswith(b"\xd0\x30"):
		raise ValueError(f"{CLASS}.{METHOD}: unexpected code")
	return body, code


def patch_abc(abc_bytes):
	report = {"army_ready": 0}
	if CLASS.encode() not in abc_bytes:
		return abc_bytes, report
	abc = Abc(abc_bytes)
	body, code = _body(abc_bytes, abc)
	if _patched(abc_bytes, abc, code):
		return abc_bytes, report
	army = _most_used(abc_bytes, abc, "armyReady", b"\x60%")
	text = _most_used(abc_bytes, abc, "text", b"\x66%")
	util = _most_used(abc_bytes, abc, "TextFieldUtil", b"\x60%")
	language = _most_used(abc_bytes, abc, "Language", b"\x60%")
	literal = _most_used(abc_bytes, abc, "getLiteral", b"\x46%\x01")
	set_html = _most_used(abc_bytes, abc, "setHTML", b"\x4f%\x02")
	abc_bytes, S = add_strings(abc_bytes, [DEFAULT])
	abc = Abc(abc_bytes)
	body, code = _body(abc_bytes, abc)
	new_code = assemble([
		b"\xd0\x30",
		b"\x60" + army + b"\x66" + text + b"\x2c" + S[DEFAULT], (0x14, "keep"),  # ifne
		b"\x60" + util + b"\x60" + army + b"\x60" + language + b"\x25" + u30_bytes(STRING_ID)
		+ b"\x46" + literal + b"\x01" + b"\x4f" + set_html + b"\x02",
		("label", "keep"),
		code[2:],
	])
	report["army_ready"] = 1
	return _rewrite(abc_bytes, {body[0]: (new_code, 4, None)}), report


def _patched(abc_bytes, abc, code):
	"""onLoaded begins with the test (pushshort STRING_ID; callproperty getLiteral)."""
	return b"\x25" + u30_bytes(STRING_ID) + b"\x46" in code[:64]


def state(body):
	"""'patched', 'original' or None (no popup to patch) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if CLASS.encode() not in abc_bytes:
				continue
			abc = Abc(abc_bytes)
			try:
				method_code = _body(abc_bytes, abc)[1]
			except ValueError:
				return None
			return "patched" if _patched(abc_bytes, abc, method_code) else "original"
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
		print(f"{src}: no popup of the quests to patch, not written")
		return 1
	new_body, report = patch_swf(body, patch_abc)
	if state(new_body) != "patched":
		print(f"{src}: not written: {report}")
		return 1
	header = b"CWS" + bytes([version]) + struct.pack("<I", len(new_body) + 8)
	with open(dst, "wb") as f:
		f.write(header + zlib.compress(new_body, 9))
	print(f"{dst}: the line of the army of the quests is translated")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
