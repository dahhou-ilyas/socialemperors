// Social Empires desktop app.
// Starts the local game server, then shows the game in its own window
// with the bundled Ruffle player. No browser, no Flash Player, no internet.

const { app, BrowserWindow, Menu, shell, dialog, session } = require('electron');
const fs = require('fs');
const path = require('path');
const { GameServer } = require('./server-process');
const { SaveManager } = require('./saves');

const APP_TITLE = 'Social Empires';
const PROJECT_URL = 'https://github.com/dahhou-ilyas/socialemperors';

let mainWindow = null;
let loadingWindow = null;
let server = null;

// Ruffle renders with WebGL/WebGPU: use the GPU even on blocklisted drivers,
// the software fallback is much slower.
app.commandLine.appendSwitch('ignore-gpu-blocklist');
app.commandLine.appendSwitch('enable-gpu-rasterization');

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });
  app.whenReady().then(start);
}

function isLocal(url) {
  return server && url.startsWith(server.url);
}

function createLoadingWindow() {
  loadingWindow = new BrowserWindow({
    width: 420,
    height: 260,
    frame: false,
    resizable: false,
    show: false,
    backgroundColor: '#669C2C',
    icon: path.join(__dirname, 'resources', 'icon.png'),
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  loadingWindow.loadFile(path.join(__dirname, 'loading.html'));
  loadingWindow.once('ready-to-show', () => loadingWindow.show());
}

function createMainWindow(url) {
  mainWindow = new BrowserWindow({
    width: 1100,
    height: 860,
    minWidth: 800,
    minHeight: 640,
    show: false,
    title: APP_TITLE,
    backgroundColor: '#669C2C',
    icon: path.join(__dirname, 'resources', 'icon.png'),
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      backgroundThrottling: false, // keep timers running while the window is in the background
      autoplayPolicy: 'no-user-gesture-required', // music and sounds also after a reload (F5, speed change)
      spellcheck: false,
    },
  });

  mainWindow.webContents.setWindowOpenHandler(({ url: target }) => {
    if (isLocal(target)) {
      // In-game popups (PVP ranking, potions, hire friends) open in app windows
      return {
        action: 'allow',
        overrideBrowserWindowOptions: {
          parent: mainWindow,
          width: 820,
          height: 700,
          autoHideMenuBar: true,
          icon: path.join(__dirname, 'resources', 'icon.png'),
          webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
        },
      };
    }
    if (/^https?:\/\//.test(target)) shell.openExternal(target);
    return { action: 'deny' };
  });

  mainWindow.webContents.on('will-navigate', (event, target) => {
    if (!isLocal(target)) {
      event.preventDefault();
      if (/^https?:\/\//.test(target)) shell.openExternal(target);
    }
  });

  mainWindow.on('page-title-updated', (event) => {
    event.preventDefault();
    mainWindow.setTitle(APP_TITLE);
  });

  mainWindow.once('ready-to-show', () => {
    if (loadingWindow) {
      loadingWindow.destroy();
      loadingWindow = null;
    }
    mainWindow.show();
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });

  // Push the saved display settings into the page before the game starts
  mainWindow.webContents.on('did-finish-load', () => applySettings(false));

  mainWindow.loadURL(url + '/');
}

// Display settings (also mirrored in the page's localStorage, read by ruffle.html)
const DEFAULT_SETTINGS = { quality: 'high', fit: true, lang: 'fr', speed: 1, harvest: 1 };

function settingsPath() {
  return path.join(app.getPath('userData'), 'desktop-settings.json');
}

function loadSettings() {
  try {
    return { ...DEFAULT_SETTINGS, ...JSON.parse(fs.readFileSync(settingsPath(), 'utf-8')) };
  } catch {
    return { ...DEFAULT_SETTINGS };
  }
}

function saveSettings(settings) {
  try {
    fs.writeFileSync(settingsPath(), JSON.stringify(settings, null, 2));
  } catch {
    // not critical
  }
}

let settings = DEFAULT_SETTINGS;

async function applySettings(reload) {
  if (!mainWindow) return;
  const js =
    `localStorage.setItem('se_quality', ${JSON.stringify(settings.quality)});` +
    `localStorage.setItem('se_fit', ${JSON.stringify(settings.fit ? 'fit' : 'original')});` +
    `localStorage.setItem('se_lang', ${JSON.stringify(settings.lang)});`;
  try {
    await mainWindow.webContents.executeJavaScript(js);
  } catch {
    // page not ready yet
  }
  if (reload && mainWindow.webContents.getURL().includes('/play')) mainWindow.reload();
}

function setSetting(key, value) {
  settings = { ...settings, [key]: value };
  saveSettings(settings);
  applySettings(true);
}

function gameplayEnv() {
  return { SE_GAME_SPEED: String(settings.speed || 1), SE_HARVEST: String(settings.harvest || 1) };
}

// Reload the game window after a server restart (the port can change)
function reloadGame(url) {
  if (mainWindow) mainWindow.loadURL(url + (mainWindow.webContents.getURL().includes('/play') ? '/play' : '/'));
  if (encyclopediaWindow) encyclopediaWindow.close();
}

let saveManager = null;
async function runSaveAction(action) {
  if (restarting) return;
  restarting = true;
  try {
    await saveManager[action]();
  } catch (err) {
    dialog.showErrorBox('Social Empires', err.message);
  } finally {
    restarting = false;
  }
}

// Speed and harvest are applied to the game config when the server starts: restart it
let restarting = false;
async function setGameplay(key, value) {
  if (restarting || Number(settings[key]) === value) return;
  restarting = true;
  settings = { ...settings, [key]: value };
  saveSettings(settings);
  try {
    reloadGame(await server.restart(null, gameplayEnv()));
  } catch (err) {
    dialog.showErrorBox('Social Empires', `Le serveur de jeu n'a pas pu redémarrer.\n\n${err.message}`);
  } finally {
    restarting = false;
    buildMenu();
  }
}

let encyclopediaWindow = null;

function openEncyclopedia() {
  if (encyclopediaWindow) {
    encyclopediaWindow.focus();
    return;
  }
  encyclopediaWindow = new BrowserWindow({
    width: 1000,
    height: 760,
    title: 'Encyclopédie - Social Empires',
    autoHideMenuBar: true,
    backgroundColor: '#f3ecd2',
    icon: path.join(__dirname, 'resources', 'icon.png'),
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  encyclopediaWindow.on('closed', () => (encyclopediaWindow = null));
  encyclopediaWindow.loadURL(server.url + '/encyclopedia');
}

function buildMenu() {
  const quality = (label, value) => ({
    label,
    type: 'radio',
    checked: settings.quality === value,
    click: () => setSetting('quality', value),
  });
  const language = (label, value) => ({
    label,
    type: 'radio',
    checked: settings.lang === value,
    click: () => setSetting('lang', value),
  });
  const gameplay = (label, key, value) => ({
    label,
    type: 'radio',
    checked: Number(settings[key]) === value,
    click: () => setGameplay(key, value),
  });
  const template = [
    {
      label: 'Jeu',
      submenu: [
        { label: 'Écran de connexion', accelerator: 'CmdOrCtrl+H', click: () => mainWindow && mainWindow.loadURL(server.url + '/') },
        { label: 'Encyclopédie', accelerator: 'CmdOrCtrl+E', click: () => openEncyclopedia() },
        { label: 'Recharger', accelerator: 'F5', click: () => mainWindow && mainWindow.reload() },
        { type: 'separator' },
        { label: 'Plein écran', role: 'togglefullscreen', accelerator: 'F11' },
        { label: 'Zoom avant', role: 'zoomIn', accelerator: 'CmdOrCtrl+=' },
        { label: 'Zoom arrière', role: 'zoomOut', accelerator: 'CmdOrCtrl+-' },
        { label: 'Taille réelle', role: 'resetZoom', accelerator: 'CmdOrCtrl+0' },
        { type: 'separator' },
        { label: 'Quitter', role: 'quit' },
      ],
    },
    {
      label: 'Affichage',
      submenu: [
        {
          label: 'Adapter le jeu à la fenêtre',
          type: 'checkbox',
          checked: settings.fit,
          click: (item) => setSetting('fit', item.checked),
        },
        { type: 'separator' },
        { label: 'Qualité graphique', enabled: false },
        quality('Haute', 'high'),
        quality('Moyenne (plus rapide)', 'medium'),
        quality('Basse (PC modestes)', 'low'),
        { type: 'separator' },
        { label: 'Langue du jeu', enabled: false },
        language('Français', 'fr'),
        language('English', 'en'),
      ],
    },
    {
      label: 'Partie',
      submenu: [
        { label: 'Vitesse de production et d\'entraînement', enabled: false },
        gameplay('Normale (x1)', 'speed', 1),
        gameplay('Rapide (x2)', 'speed', 2),
        gameplay('Très rapide (x4)', 'speed', 4),
        { type: 'separator' },
        { label: 'Ressources récoltées', enabled: false },
        gameplay('Normales (x1)', 'harvest', 1),
        gameplay('Abondantes (x2)', 'harvest', 2),
        gameplay('Très abondantes (x3)', 'harvest', 3),
      ],
    },
    {
      label: 'Fichiers',
      submenu: [
        { label: 'Restaurer une sauvegarde automatique…', click: () => runSaveAction('restoreBackup') },
        { label: 'Exporter une sauvegarde…', click: () => runSaveAction('exportSave') },
        { label: 'Importer une sauvegarde…', click: () => runSaveAction('importSave') },
        { type: 'separator' },
        { label: 'Ouvrir le dossier des sauvegardes', click: () => shell.openPath(path.join(server.dataDir, 'saves')) },
        { label: 'Ouvrir le dossier des mods', click: () => shell.openPath(path.join(server.dataDir, 'mods')) },
        { label: 'Ouvrir les journaux', click: () => shell.openPath(path.join(server.dataDir, 'logs')) },
        { label: 'Modifier la configuration du serveur', click: () => shell.openPath(path.join(server.dataDir, 'server_config.json')) },
      ],
    },
    {
      label: 'Aide',
      submenu: [
        { label: 'Projet sur GitHub', click: () => shell.openExternal(PROJECT_URL) },
        { label: 'Outils de développement', accelerator: 'CmdOrCtrl+Shift+I', role: 'toggleDevTools' },
        {
          label: 'À propos',
          click: () =>
            dialog.showMessageBox(mainWindow, {
              type: 'info',
              title: APP_TITLE,
              message: `${APP_TITLE} ${app.getVersion()}`,
              detail:
                'Version desktop du projet de préservation Social Emperors.\n' +
                'Serveur de jeu local + lecteur Flash Ruffle intégré.\n\n' +
                `Données : ${server.dataDir}\n\nLicence GPL v3.`,
            }),
        },
      ],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

async function start() {
  // Block every request that does not go to the local game server.
  session.defaultSession.webRequest.onBeforeRequest((details, callback) => {
    const u = details.url;
    const allowed = u.startsWith('http://127.0.0.1:') || u.startsWith('file:') || u.startsWith('devtools:') || u.startsWith('data:') || u.startsWith('blob:');
    callback({ cancel: !allowed });
  });

  createLoadingWindow();
  server = new GameServer(app);
  saveManager = new SaveManager(server, () => mainWindow, reloadGame, gameplayEnv);
  try {
    settings = loadSettings();
    // Static files are cached by the browser; start clean after an update
    if (settings.appVersion !== app.getVersion()) {
      await session.defaultSession.clearCache();
      settings = { ...settings, appVersion: app.getVersion() };
      saveSettings(settings);
    }
    const url = await server.start(null, gameplayEnv());
    buildMenu();
    createMainWindow(url);
  } catch (err) {
    if (loadingWindow) loadingWindow.destroy();
    dialog.showErrorBox(
      'Social Empires - erreur de démarrage',
      `Le serveur de jeu n'a pas pu démarrer.\n\n${err.message}\n\nJournal : ${path.join(app.getPath('userData'), 'logs', 'server.log')}`
    );
    server.stop();
    app.quit();
  }
}

app.on('window-all-closed', () => {
  app.quit();
});

app.on('before-quit', () => {
  if (server) server.stop();
});
