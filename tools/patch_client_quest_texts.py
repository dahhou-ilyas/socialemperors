"""Texts of the popups of the quests that stayed in English in every language.

Some text fields of the popups of the quests show the text written in the field itself (in
English) instead of a string of the config (Language.getLiteral, translated by config/lang):

- PopupLoadingQuest (the popup that opens a quest): the line "Your Army is ready to start the
  battle!" (armyReady, shown once the quest is loaded: onLoaded; the quests of the ship, the
  zeppelin... write their own line in it) and "loading..." (loadingText, under the stars while
  the quest loads). onLoaded and setFrame (called by the constructor, for every kind of quest)
  now begin with

      if (armyReady.text == "Your Army is ready to start the battle!")
          TextFieldUtil.setHTML(armyReady, Language.getLiteral(20036));   // onLoaded
      if (loadingText.text == "loading...")
          TextFieldUtil.setHTML(loadingText, Language.getLiteral(20037)); // setFrame

  20036 and 20037 are POPUP_QUEST_ARMY_READY and POPUP_QUEST_LOADING of
  config/content/game_texts.json.

- PopupQuestFinished (the results of a quest): its two tabs (btnResults, btnUnitsSaved) get
  their labels (POPUP_QUESTEND_BUT_RESULTS, POPUP_QUESTEND_BUT_USAVED) in the constructor,
  then initializeButtonsArmies, resultsClick and btnUnitsSavedClick change the frame of the
  tabs (selected or not): the label of the new frame is another text field, in English ("Your
  units lost"). These three methods now end by setting both labels again (the code of the
  constructor).

Usage: python tools/patch_client_quest_texts.py <in.swf> [out.swf]   (default: in place)
       python tools/patch_client_quest_texts.py --check <file.swf>
"""
import re
import struct
import sys
import zlib

from patch_client_battle import U30
from patch_client_isles import _rewrite, add_strings, assemble, class_methods
from patch_client_lands import Abc, Reader, abc_offset, patch_swf, read_swf, tags, u30_bytes

LOADING_CLASS, FINISHED_CLASS = "PopupLoadingQuest", "PopupQuestFinished"
# (method, text field, text of the field, string id) of PopupLoadingQuest
LINES = (
	("onLoaded", "armyReady", "Your Army is ready to start the battle!", 20036),
	("setFrame", "loadingText", "loading...", 20037),
)
TABS = (("btnResults", "POPUP_QUESTEND_BUT_RESULTS"), ("btnUnitsSaved", "POPUP_QUESTEND_BUT_USAVED"))
TAB_METHODS = ("initializeButtonsArmies", "resultsClick", "btnUnitsSavedClick")


def _most_used(abc_bytes, abc, name, fmt):
	"""The encoded multiname `name` found most often as fmt % mn in the block."""
	found = sorted(((abc_bytes.count(fmt.replace(b"%", m)), m) for m in abc.mn(name)), reverse=True)
	if not found or not found[0][0]:
		raise ValueError(f"multiname {name} not found")
	return found[0][1]


def _body(abc_bytes, abc, cls, name):
	method = class_methods(abc_bytes).get((cls, name))
	body = next((b for b in abc.bodies if b[2] == method), None)
	if body is None:
		raise ValueError(f"{cls}.{name} not found")
	code = abc_bytes[body[7]:body[7] + body[8]]
	if not code.startswith(b"\xd0\x30") or not code.endswith(b"\x47"):
		raise ValueError(f"{cls}.{name}: unexpected code")
	return body, code


def _literal(abc_bytes, abc):
	"""Bytes of `TextFieldUtil`, `Language`, `callproperty getLiteral 1`, `callpropvoid setHTML 2`."""
	return (b"\x60" + _most_used(abc_bytes, abc, "TextFieldUtil", b"\x60%"),
		b"\x60" + _most_used(abc_bytes, abc, "Language", b"\x60%"),
		b"\x46" + _most_used(abc_bytes, abc, "getLiteral", b"\x46%\x01") + b"\x01",
		b"\x4f" + _most_used(abc_bytes, abc, "setHTML", b"\x4f%\x02") + b"\x02")


def _labels(abc_bytes, abc):
	"""The code of the constructor of PopupQuestFinished that sets the labels of the two tabs:
	TextFieldUtil.setHTML(this.<tab>.lbl, Language.getLiteral(Language.<key>)) for both tabs."""
	set_label = (rb"\x60" + U30 + rb"\xd0\x66(" + U30 + rb")\x66" + U30 + rb"\x60(" + U30 + rb")\x60\2\x66("
		+ U30 + rb")\x46" + U30 + rb"\x01\x4f" + U30 + rb"\x02")
	found = []
	for m in re.finditer(set_label + set_label.replace(b"\\2", b"\\5"), abc_bytes):
		names = [abc.names[Reader(m.group(i), 0).u30()] for i in (1, 3, 4, 6)]
		if names == [TABS[0][0], TABS[0][1], TABS[1][0], TABS[1][1]]:
			found.append(m.group(0))
	if len(set(found)) != 1:  # (once patched, the methods of the tabs have the same code)
		raise ValueError(f"{FINISHED_CLASS}: the labels of the tabs are not set as expected")
	return found[0]


def _line_done(code, string_id):
	return b"\x25" + u30_bytes(string_id) + b"\x46" in code[:64]


def _todo(abc_bytes, abc):
	"""{part: (body, code)} of the parts not patched yet."""
	todo = {}
	for method, _, _, string_id in LINES:
		body, code = _body(abc_bytes, abc, LOADING_CLASS, method)
		if not _line_done(code, string_id):
			todo[method] = (body, code)
	labels = _labels(abc_bytes, abc)
	for method in TAB_METHODS:
		body, code = _body(abc_bytes, abc, FINISHED_CLASS, method)
		if not code.endswith(labels + b"\x47"):
			todo[method] = (body, code)
	return todo


def patch_abc(abc_bytes):
	report = {}
	if LOADING_CLASS.encode() not in abc_bytes or FINISHED_CLASS.encode() not in abc_bytes:
		return abc_bytes, report
	abc = Abc(abc_bytes)
	if not _todo(abc_bytes, abc):
		return abc_bytes, report
	abc_bytes, S = add_strings(abc_bytes, [text for _, _, text, _ in LINES])
	abc = Abc(abc_bytes)
	util, language, literal, set_html = _literal(abc_bytes, abc)
	text = _most_used(abc_bytes, abc, "text", b"\x66%")
	todo = _todo(abc_bytes, abc)
	changes = {}
	for method, field, default, string_id in LINES:
		if method not in todo:
			continue
		body, code = todo[method]
		f = b"\x60" + _most_used(abc_bytes, abc, field, b"\x60%")
		changes[body[0]] = (assemble([
			b"\xd0\x30",
			f + b"\x66" + text + b"\x2c" + S[default], (0x14, "keep"),  # ifne
			util + f + language + b"\x25" + u30_bytes(string_id) + literal + set_html,
			("label", "keep"),
			code[2:],
		]), 4, None)
		report[method] = 1
	labels = _labels(abc_bytes, abc)
	for method in TAB_METHODS:
		if method in todo:
			body, code = todo[method]
			changes[body[0]] = (code[:-1] + labels + b"\x47", 4, None)
			report[method] = 1
	return _rewrite(abc_bytes, changes), report


def state(body):
	"""'patched', 'original' (some part to patch) or None (nothing to patch) for a SWF body."""
	for code, tag_start, start, end in tags(body):
		if code in (72, 82):
			abc_bytes = body[abc_offset(body, start, code):end]
			if LOADING_CLASS.encode() not in abc_bytes:
				continue
			try:
				return "original" if _todo(abc_bytes, Abc(abc_bytes)) else "patched"
			except ValueError:
				return None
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
	print(f"{dst}: texts of the popups of the quests translated ({', '.join(report)})")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
