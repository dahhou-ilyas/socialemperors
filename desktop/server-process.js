// Starts and stops the local Social Empires game server (Python / Flask).
//
// - Packaged app: runs the PyInstaller build shipped in resources/server/.
// - Development (npm start): runs ../server.py with the system Python.

const { spawn, execFile } = require('child_process');
const crypto = require('crypto');
const fs = require('fs');
const http = require('http');
const net = require('net');
const path = require('path');

const HOST = '127.0.0.1';

function findFreePort(preferred) {
  return new Promise((resolve) => {
    const tryPort = (port) => {
      const srv = net.createServer();
      srv.once('error', () => (port === 0 ? resolve(0) : tryPort(0)));
      srv.once('listening', () => {
        const { port: freePort } = srv.address();
        srv.close(() => resolve(freePort));
      });
      srv.listen(port, HOST);
    };
    tryPort(preferred);
  });
}

function serverCommand(app) {
  if (app.isPackaged) {
    const dir = path.join(process.resourcesPath, 'server');
    const exe = process.platform === 'win32' ? 'social-empires-server.exe' : 'social-empires-server';
    return { command: path.join(dir, exe), args: [], cwd: dir };
  }
  const repoRoot = path.resolve(__dirname, '..');
  const python = process.env.SE_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
  return { command: python, args: ['-u', 'server.py'], cwd: repoRoot };
}

function ping(url) {
  return new Promise((resolve) => {
    const req = http.get(url, { timeout: 1500 }, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => {
      req.destroy();
      resolve(false);
    });
  });
}

class GameServer {
  constructor(app) {
    this.app = app;
    this.proc = null;
    this.port = 0;
    this.logTail = [];
    this.exited = false;
  }

  get url() {
    return `http://${HOST}:${this.port}`;
  }

  get dataDir() {
    return this.app.getPath('userData');
  }

  // Kept between launches so the login session survives a server restart
  secretKey() {
    const file = path.join(this.dataDir, 'secret.key');
    try {
      const key = fs.readFileSync(file, 'utf-8').trim();
      if (key.length >= 32) return key;
    } catch (e) {
      // first launch
    }
    const key = crypto.randomBytes(24).toString('hex');
    fs.mkdirSync(this.dataDir, { recursive: true });
    fs.writeFileSync(file, key, { mode: 0o600 });
    return key;
  }

  async start(onLog, extraEnv = {}) {
    this.exited = false;
    this.logTail = [];
    this.port = await findFreePort(5050);
    const { command, args, cwd } = serverCommand(this.app);

    const logsDir = path.join(this.dataDir, 'logs');
    fs.mkdirSync(logsDir, { recursive: true });
    const logFile = fs.createWriteStream(path.join(logsDir, 'server.log'), { flags: 'w' });

    this.proc = spawn(command, args, {
      cwd,
      windowsHide: true,
      env: {
        ...process.env,
        SE_DESKTOP: '1',
        SE_OFFLINE: process.env.SE_OFFLINE || '1',
        SE_DATA_DIR: this.dataDir,
        SE_HOST: HOST,
        SE_PORT: String(this.port),
        SE_SECRET_KEY: this.secretKey(),
        ...extraEnv,
        PYTHONIOENCODING: 'utf-8',
        PYTHONUNBUFFERED: '1',
      },
    });

    const onData = (chunk) => {
      const text = chunk.toString();
      logFile.write(text);
      for (const line of text.split(/\r?\n/)) {
        if (!line.trim()) continue;
        this.logTail.push(line);
        if (this.logTail.length > 40) this.logTail.shift();
        if (onLog) onLog(line);
      }
    };
    this.proc.stdout.on('data', onData);
    this.proc.stderr.on('data', onData);
    this.proc.on('error', (err) => onData(`Could not start the game server: ${err.message}`));
    this.proc.on('exit', (code) => {
      this.exited = true;
      onData(`Game server stopped (code ${code}).`);
      logFile.end();
    });

    // Loading the game config and saves can take a while on slow disks.
    const deadline = Date.now() + 120000;
    while (Date.now() < deadline) {
      if (this.exited) throw new Error(this.logTail.slice(-15).join('\n'));
      if (await ping(`${this.url}/desktop/health`)) return this.url;
      await new Promise((r) => setTimeout(r, 300));
    }
    throw new Error('The game server did not start in time.\n\n' + this.logTail.slice(-15).join('\n'));
  }

  // Stop the server and wait until the process is gone
  async stopAndWait() {
    if (!this.proc || this.exited) return;
    const proc = this.proc;
    const gone = new Promise((resolve) => proc.once('exit', resolve));
    this.stop();
    await Promise.race([gone, new Promise((r) => setTimeout(r, 10000))]);
  }

  async restart(onLog, extraEnv = {}) {
    await this.stopAndWait();
    return this.start(onLog, extraEnv);
  }

  stop() {
    if (!this.proc || this.exited) return;
    const pid = this.proc.pid;
    if (process.platform === 'win32') {
      // Kill the whole tree: the PyInstaller bootloader starts a child process.
      execFile('taskkill', ['/pid', String(pid), '/T', '/F'], () => {});
    } else {
      this.proc.kill('SIGTERM');
    }
  }
}

module.exports = { GameServer };
