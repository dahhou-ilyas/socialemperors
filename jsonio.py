import json
import os
import tempfile


def load_json(path):
	# Always UTF-8: Windows would otherwise use the local code page (cp1252...)
	with open(path, 'r', encoding='utf-8') as f:
		return json.load(f)


def write_json_atomic(path, data, indent='\t'):
	# Write to a temp file in the same folder, then swap it in.
	# If the game is closed or crashes while saving, the old file stays intact.
	directory = os.path.dirname(os.path.abspath(path))
	fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=directory)
	try:
		with os.fdopen(fd, 'w', encoding='utf-8') as f:
			json.dump(data, f, indent=indent)
			f.flush()
			os.fsync(f.fileno())
		os.replace(tmp_path, path)
	except BaseException:
		try:
			os.remove(tmp_path)
		except OSError:
			pass
		raise
