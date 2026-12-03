import sys
import os
import shutil

# Bundled data (extracted to a temp dir)

TMP_BUNDLED_DIR = sys._MEIPASS if getattr(sys, 'frozen', None) else "."

ASSETS_DIR = os.path.join(TMP_BUNDLED_DIR, "assets")
STUB_DIR = os.path.join(TMP_BUNDLED_DIR, "stub")
TEMPLATES_DIR = os.path.join(TMP_BUNDLED_DIR, "templates")
VILLAGES_DIR = os.path.join(TMP_BUNDLED_DIR, "villages")
QUESTS_DIR = os.path.join(VILLAGES_DIR, "quests")
CONFIG_DIR = os.path.join(TMP_BUNDLED_DIR, "config")
CONFIG_PATCH_DIR = os.path.join(CONFIG_DIR, "patch")

# Not bundled data (next to server EXE, or in the folder given by SE_DATA_DIR)
# The desktop app sets SE_DATA_DIR to the user's application data folder so
# saves survive updates and the install folder can stay read-only.

BASE_DIR = os.environ.get("SE_DATA_DIR", ".")

# Desktop mode: the game runs inside the desktop app window (Ruffle only)
DESKTOP_MODE = os.environ.get("SE_DESKTOP", "0") == "1"
# Offline mode: never try to download anything from the internet
OFFLINE_MODE = os.environ.get("SE_OFFLINE", "1" if DESKTOP_MODE else "0") == "1"

MODS_DIR = os.path.join(BASE_DIR, "mods")
SAVES_DIR = os.path.join(BASE_DIR, "saves")
ENEMIES_DIR = os.path.join(BASE_DIR, "enemy")
FRIENDS_DIR = os.path.join(BASE_DIR, "friend")
CACHE_DIR = os.path.join(BASE_DIR, "cache")
LOGS_DIR = os.path.join(BASE_DIR, "logs")

SERVER_CONFIG_PATH = os.path.join(BASE_DIR, "server_config.json")
DEFAULT_SERVER_CONFIG_PATH = os.path.join(TMP_BUNDLED_DIR, "server_config.json")


def ensure_data_dir():
	# Create the user data folder and copy the editable default files into it
	os.makedirs(BASE_DIR, exist_ok=True)
	os.makedirs(MODS_DIR, exist_ok=True)

	if not os.path.exists(SERVER_CONFIG_PATH) and os.path.exists(DEFAULT_SERVER_CONFIG_PATH):
		shutil.copyfile(DEFAULT_SERVER_CONFIG_PATH, SERVER_CONFIG_PATH)

	default_mods = os.path.join(TMP_BUNDLED_DIR, "mods", "mods.txt")
	user_mods = os.path.join(MODS_DIR, "mods.txt")
	if not os.path.exists(user_mods) and os.path.exists(default_mods):
		shutil.copyfile(default_mods, user_mods)


if os.path.abspath(BASE_DIR) != os.path.abspath(TMP_BUNDLED_DIR):
	ensure_data_dir()
