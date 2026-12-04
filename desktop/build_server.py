"""Build the game server with PyInstaller for the desktop app.

Output: desktop/build/server/ (copied into the Electron app by electron-builder).
Run from anywhere: python desktop/build_server.py
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORK = os.path.join(HERE, "build", "pyinstaller")
OUT = os.path.join(HERE, "build", "server")
NAME = "social-empires-server"

DATA = [
	("assets", "assets"),
	("config", "config"),
	("stub", "stub"),
	("templates", "templates"),
	("villages", "villages"),
	("mods/mods.txt", "mods"),
	("server_config.json", "."),
]


def main():
	shutil.rmtree(OUT, ignore_errors=True)
	args = [
		sys.executable, "-m", "PyInstaller",
		"--noconfirm",
		"--onedir",
		"--console",
		"--noupx",
		"--contents-directory", "bundle",
		"--name", NAME,
		"--paths", ROOT,
		"--workpath", WORK,
		"--specpath", WORK,
		"--distpath", os.path.join(WORK, "dist"),
		"--hidden-import", "asgiref.sync",
	]
	icon = os.path.join(HERE, "resources", "icon.ico")
	if os.path.exists(icon) and sys.platform == "win32":
		args += ["--icon", icon]
	for src, dest in DATA:
		args += ["--add-data", f"{os.path.join(ROOT, src)}{os.pathsep}{dest}"]
	args.append(os.path.join(ROOT, "server.py"))

	print(" [+] Running PyInstaller...")
	subprocess.check_call(args, cwd=ROOT)
	shutil.move(os.path.join(WORK, "dist", NAME), OUT)
	print(f" [+] Server built in {OUT}")


if __name__ == "__main__":
	main()
