import os
import json
import logging

from bundle import SERVER_CONFIG_PATH, DEFAULT_SERVER_CONFIG_PATH

log = logging.getLogger('__main__')

__SERVER_CONFIG = {}

def _merge_defaults(config, defaults):
	# Add settings that are missing from an older config file, keep user values
	for key, value in defaults.items():
		if key not in config:
			config[key] = value
		elif isinstance(value, dict) and isinstance(config[key], dict):
			_merge_defaults(config[key], value)
	return config

def initialize(config_path):
	try:
		global __SERVER_CONFIG
		__SERVER_CONFIG = json.load(open(config_path, 'r', encoding='utf-8'))
		if os.path.abspath(config_path) != os.path.abspath(DEFAULT_SERVER_CONFIG_PATH) and os.path.exists(DEFAULT_SERVER_CONFIG_PATH):
			_merge_defaults(__SERVER_CONFIG, json.load(open(DEFAULT_SERVER_CONFIG_PATH, 'r', encoding='utf-8')))
		log.info(f" * Server configured successfully")
	except:
		log.info(" * Server configuration file is corrupted")
		log.info("   the server cannot start!")
		exit(1)

	# Environment overrides (used by the desktop app to pick a free port)
	if "SE_HOST" in os.environ:
		__SERVER_CONFIG["server"]["ip"] = os.environ["SE_HOST"]
	if "SE_PORT" in os.environ:
		__SERVER_CONFIG["server"]["port"] = int(os.environ["SE_PORT"])

def get_server_config():
	return __SERVER_CONFIG

log.info(" [+] Loading Server configuration")
initialize(SERVER_CONFIG_PATH)
