import os
import logging

from bundle import CONFIG_DIR
from jsonio import load_json

log = logging.getLogger('__main__')

# Game translations.
# The English texts come from config/patch/0-language_en.json (localization_strings).
# config/lang/<code>.json maps a string name to its translation, for example:
#   { "TUTORIAL_INTRO_TITULO": "Bienvenue dans votre Empire !" }
# Missing names keep the English text, so a translation can be partial.

LANG_DIR = os.path.join(CONFIG_DIR, "lang")

_translations = {}
_localized_strings = {}


def available_languages():
	langs = ["en"]
	if os.path.isdir(LANG_DIR):
		langs += sorted(os.path.splitext(f)[0] for f in os.listdir(LANG_DIR) if f.endswith(".json"))
	return langs


def _load(lang):
	if lang not in _translations:
		path = os.path.join(LANG_DIR, f"{lang}.json")
		try:
			_translations[lang] = load_json(path) if os.path.exists(path) else {}
		except (ValueError, OSError):
			log.info(f" * Could not load translation {path}")
			_translations[lang] = {}
	return _translations[lang]


def localize_config(config, lang):
	# Returns the config with translated localization_strings (shallow copy, cached)
	lang = (lang or "en").lower()[:5]
	if lang == "en":
		return config
	translations = _load(lang)
	if not translations:
		return config

	strings = config.get("localization_strings", [])
	key = (lang, id(strings))
	if key not in _localized_strings:
		_localized_strings[key] = [
			{**s, "text": translations.get(s.get("name"), s.get("text"))} for s in strings
		]

	# Goal texts live in the goals list, translated with GOAL_<id>_TITLE / GOAL_<id>_DESC
	goals = config.get("goals", [])
	gkey = (lang, "goals", id(goals))
	if gkey not in _localized_strings:
		_localized_strings[gkey] = [
			{**g,
			 "title": translations.get(f"GOAL_{g['id']}_TITLE", g["title"]),
			 "description": translations.get(f"GOAL_{g['id']}_DESC", g["description"])}
			for g in goals
		]
	# Rank names live in levels (RANK_<NAME>, e.g. RANK_SECOND_LIEUTENANT) and honor_levels (HONOR_RANK_<id>)
	levels = config.get("levels", [])
	lkey = (lang, "levels", id(levels))
	if lkey not in _localized_strings:
		_localized_strings[lkey] = [
			{**l, "name": translations.get("RANK_" + str(l.get("name", "")).upper().replace(" ", "_"), l.get("name"))}
			for l in levels
		]
	honor = config.get("honor_levels", [])
	hkey = (lang, "honor", id(honor))
	if hkey not in _localized_strings:
		_localized_strings[hkey] = [
			{**h, "rank": translations.get(f"HONOR_RANK_{h.get('id')}", h.get("rank"))} for h in honor
		]
	# Shop tabs: categories.<id>.sub[].name (STORE_SUB_<NAME>, e.g. STORE_SUB_SIEGE_WEAPONS)
	categories = config.get("categories", {})
	ckey = (lang, "categories", id(categories))
	if ckey not in _localized_strings:
		def sub_name(name):
			return translations.get("STORE_SUB_" + str(name).upper().replace(" ", "_"), name)
		_localized_strings[ckey] = {
			cid: {**cat, "sub": [{**sub, "name": sub_name(sub.get("name", ""))} for sub in cat.get("sub", [])]}
			for cid, cat in categories.items()
		} if isinstance(categories, dict) else categories
	# Names and descriptions of the items added by config/content (ITEM_<id>_NAME, ITEM_<id>_DESC)
	items = config.get("items", [])
	ikey = (lang, "items", id(items))
	if ikey not in _localized_strings:
		def item_text(item):
			name = translations.get(f"ITEM_{item.get('id')}_NAME")
			desc = translations.get(f"ITEM_{item.get('id')}_DESC")
			if name is None and desc is None:
				return item
			item = dict(item)
			if name is not None:
				item["name"] = name
			if desc is not None:
				item["description"] = desc
			return item
		_localized_strings[ikey] = [item_text(i) for i in items]
	return {**config, "localization_strings": _localized_strings[key], "goals": _localized_strings[gkey],
		"levels": _localized_strings[lkey], "honor_levels": _localized_strings[hkey],
		"categories": _localized_strings[ckey], "items": _localized_strings[ikey]}
