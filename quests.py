import json
from jsonio import load_json
import os
import logging

log = logging.getLogger('__main__')

from bundle import QUESTS_DIR

def get_quest_map(questid):
	file = os.path.join(QUESTS_DIR, str(questid) + ".save.json")
	if not os.path.exists(file):
		return None
	d = load_json(file)
	return d