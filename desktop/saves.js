// Save management for the desktop app: export, import and restore automatic backups.
// The game server keeps saves in memory and writes them after every command,
// so it is stopped while a save file is replaced and started again afterwards.

const fs = require('fs');
const path = require('path');
const { dialog } = require('electron');

const SAVE_EXT = '.save.json';

function savesDir(dataDir) {
  return path.join(dataDir, 'saves');
}

function readSave(file) {
  const data = JSON.parse(fs.readFileSync(file, 'utf-8'));
  if (!data || !data.playerInfo || !data.playerInfo.pid || !Array.isArray(data.maps) || !data.privateState) {
    throw new Error("Ce fichier n'est pas une sauvegarde Social Empires.");
  }
  return data;
}

function listEmpires(dataDir) {
  const dir = savesDir(dataDir);
  if (!fs.existsSync(dir)) return [];
  const empires = [];
  for (const file of fs.readdirSync(dir)) {
    if (!file.endsWith(SAVE_EXT)) continue;
    try {
      const save = readSave(path.join(dir, file));
      empires.push({
        userid: file.slice(0, -SAVE_EXT.length),
        name: String(save.playerInfo.name),
        level: save.maps[0] ? save.maps[0].level : 0,
        file: path.join(dir, file),
      });
    } catch (e) {
      // unreadable save: the server restores it from its backup at startup
    }
  }
  return empires.sort((a, b) => a.name.localeCompare(b.name));
}

function listBackups(dataDir, userid) {
  const dir = path.join(savesDir(dataDir), 'backups', userid);
  if (!fs.existsSync(dir)) return [];
  return fs
    .readdirSync(dir)
    .filter((f) => f.endsWith(SAVE_EXT))
    .map((f) => ({ file: path.join(dir, f), ts: parseInt(f, 10) }))
    .filter((b) => Number.isFinite(b.ts))
    .sort((a, b) => b.ts - a.ts);
}

// Copy the current save next to the automatic backups before replacing it
function keepCurrent(dataDir, userid) {
  const current = path.join(savesDir(dataDir), userid + SAVE_EXT);
  if (!fs.existsSync(current)) return;
  const dir = path.join(savesDir(dataDir), 'backups', userid);
  fs.mkdirSync(dir, { recursive: true });
  fs.copyFileSync(current, path.join(dir, `${Math.floor(Date.now() / 1000)}${SAVE_EXT}`));
}

function writeSaveAtomic(target, content) {
  const tmp = target + '.tmp';
  fs.writeFileSync(tmp, content);
  fs.renameSync(tmp, target);
}

const formatDate = (ts) =>
  new Date(ts * 1000).toLocaleString('fr-FR', { dateStyle: 'medium', timeStyle: 'short' });

async function chooseEmpire(win, dataDir, title) {
  const empires = listEmpires(dataDir);
  if (empires.length === 0) {
    await dialog.showMessageBox(win, { type: 'info', title, message: "Aucun empire n'a encore été créé." });
    return null;
  }
  if (empires.length === 1) return empires[0];
  const shown = empires.slice(0, 12);
  const { response } = await dialog.showMessageBox(win, {
    type: 'question',
    title,
    message: 'Choisissez un empire :',
    buttons: [...shown.map((e) => `${e.name} (niveau ${e.level})`), 'Annuler'],
    cancelId: shown.length,
  });
  return response < shown.length ? shown[response] : null;
}

class SaveManager {
  // server: GameServer, reload(url): reloads the game window, env(): extra server env
  constructor(server, getWindow, reload, env) {
    this.server = server;
    this.getWindow = getWindow;
    this.reload = reload;
    this.env = env;
  }

  get dataDir() {
    return this.server.dataDir;
  }

  async replaceSave(userid, content) {
    // stop the server so it cannot overwrite the file with its in-memory copy
    await this.server.stopAndWait();
    try {
      keepCurrent(this.dataDir, userid);
      writeSaveAtomic(path.join(savesDir(this.dataDir), userid + SAVE_EXT), content);
    } finally {
      const url = await this.server.start(null, this.env());
      this.reload(url);
    }
  }

  async exportSave() {
    const win = this.getWindow();
    const empire = await chooseEmpire(win, this.dataDir, 'Exporter une sauvegarde');
    if (!empire) return;
    const safeName = empire.name.replace(/[^\w\- ]+/g, '_').trim() || 'empire';
    const { canceled, filePath } = await dialog.showSaveDialog(win, {
      title: 'Exporter une sauvegarde',
      defaultPath: `${safeName}${SAVE_EXT}`,
      filters: [{ name: 'Sauvegarde Social Empires', extensions: ['json'] }],
    });
    if (canceled || !filePath) return;
    fs.copyFileSync(empire.file, filePath);
    await dialog.showMessageBox(win, { type: 'info', title: 'Exporter une sauvegarde', message: `Empire « ${empire.name} » exporté.`, detail: filePath });
  }

  async importSave() {
    const win = this.getWindow();
    const { canceled, filePaths } = await dialog.showOpenDialog(win, {
      title: 'Importer une sauvegarde',
      properties: ['openFile'],
      filters: [{ name: 'Sauvegarde Social Empires', extensions: ['json'] }],
    });
    if (canceled || !filePaths.length) return;
    let save;
    let content;
    try {
      content = fs.readFileSync(filePaths[0], 'utf-8');
      save = readSave(filePaths[0]);
    } catch (err) {
      dialog.showErrorBox('Importer une sauvegarde', `Impossible de lire ce fichier.\n\n${err.message}`);
      return;
    }
    const userid = String(save.playerInfo.pid);
    if (!/^[\w-]+$/.test(userid)) {
      dialog.showErrorBox('Importer une sauvegarde', "Identifiant d'empire invalide dans ce fichier.");
      return;
    }
    const existing = listEmpires(this.dataDir).find((e) => e.userid === userid);
    const { response } = await dialog.showMessageBox(win, {
      type: existing ? 'warning' : 'question',
      title: 'Importer une sauvegarde',
      message: `Importer l'empire « ${save.playerInfo.name} » ?`,
      detail: existing
        ? "Cet empire existe déjà : il sera remplacé. Sa version actuelle est gardée dans les sauvegardes automatiques."
        : 'Le jeu va redémarrer.',
      buttons: ['Importer', 'Annuler'],
      cancelId: 1,
      defaultId: 0,
    });
    if (response !== 0) return;
    await this.replaceSave(userid, content);
  }

  async restoreBackup() {
    const win = this.getWindow();
    const empire = await chooseEmpire(win, this.dataDir, 'Restaurer une sauvegarde automatique');
    if (!empire) return;
    const backups = listBackups(this.dataDir, empire.userid).slice(0, 10);
    if (backups.length === 0) {
      await dialog.showMessageBox(win, {
        type: 'info',
        title: 'Restaurer une sauvegarde automatique',
        message: `Pas encore de sauvegarde automatique pour « ${empire.name} ».`,
        detail: 'Une copie est faite toutes les 15 minutes de jeu (les 10 dernières sont gardées).',
      });
      return;
    }
    const { response } = await dialog.showMessageBox(win, {
      type: 'question',
      title: 'Restaurer une sauvegarde automatique',
      message: `Revenir à quel moment pour « ${empire.name} » ?`,
      detail: "La partie actuelle est gardée dans les sauvegardes automatiques, vous pourrez y revenir.",
      buttons: [...backups.map((b) => formatDate(b.ts)), 'Annuler'],
      cancelId: backups.length,
    });
    if (response >= backups.length) return;
    let content;
    try {
      content = fs.readFileSync(backups[response].file, 'utf-8');
      JSON.parse(content);
    } catch (err) {
      dialog.showErrorBox('Restaurer une sauvegarde automatique', `Cette sauvegarde est illisible.\n\n${err.message}`);
      return;
    }
    await this.replaceSave(empire.userid, content);
  }
}

module.exports = { SaveManager, listEmpires, listBackups };
