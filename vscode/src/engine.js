// @ts-check
'use strict';
// Moteur Forge-my-Project lance par l'extension (LT01-03, option C du cadrage docs/LT01_VSCODE_SCOPING.md) :
// serveur local `server.py` en processus enfant, port libre en loopback, jeton de session aleatoire.
// Le moteur refuse d'ecrire a la racine autorisee elle-meme : la racine est le dossier parent du workspace, et la
// passerelle (bridge.js) impose le workspace comme seule destination. Aucun import de `vscode` : teste avec Node.

const {spawn, execFile} = require('node:child_process');
const crypto = require('node:crypto');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');

const CONTRACT = 1; // contrat de l'API locale attendu (GET /api/version, LT01-02)
const MIN_PYTHON = [3, 11];
const START_TIMEOUT_MS = 15000;
const STOP_TIMEOUT_MS = 5000;
const ADDRESS = /^http:\/\/127\.0\.0\.1:([1-9][0-9]{0,4})$/;

class EngineError extends Error {}

/** Verifie que l'interpreteur existe et vaut au moins Python 3.11. */
function checkPython(python) {
  return new Promise((resolve, reject) => {
    execFile(python, ['-c', 'import sys; print("%d.%d" % sys.version_info[:2])'], {timeout: 10000}, (error, stdout) => {
      if (error) {
        reject(new EngineError(`Python introuvable (${python}) : régler forge.pythonPath.`));
        return;
      }
      const [major, minor] = stdout.trim().split('.').map(Number);
      if (major < MIN_PYTHON[0] || (major === MIN_PYTHON[0] && minor < MIN_PYTHON[1])) {
        reject(new EngineError(`Python ${stdout.trim()} trop ancien : 3.11 ou plus requis (forge.pythonPath).`));
        return;
      }
      resolve(stdout.trim());
    });
  });
}

/** Dossier du moteur : il doit contenir server.py. */
function checkEngineRoot(root) {
  if (!root || !fs.existsSync(path.join(root, 'server.py'))) {
    throw new EngineError(`Moteur Forge introuvable (${root || 'non configuré'}) : régler forge.enginePath sur le dossier de Forge-my-Project.`);
  }
  return path.resolve(root);
}

/**
 * Requete JSON vers le serveur local ; le jeton de session accompagne chaque requete.
 * @returns {Promise<{status: number, body: any}>}
 */
function request(port, token, method, route, body) {
  return new Promise((resolve, reject) => {
    const payload = body === undefined ? null : Buffer.from(JSON.stringify(body), 'utf8');
    const headers = {'X-Forge-Token': token};
    if (payload) Object.assign(headers, {'Content-Type': 'application/json', 'Content-Length': payload.length});
    const req = http.request({host: '127.0.0.1', port, method, path: route, headers, timeout: 60000}, response => {
      const chunks = [];
      response.on('data', chunk => chunks.push(chunk));
      response.on('end', () => {
        const text = Buffer.concat(chunks).toString('utf8');
        let parsed = text;
        try { parsed = JSON.parse(text); } catch (error) { /* reponse texte (refus) */ }
        resolve({status: response.statusCode || 0, body: parsed});
      });
    });
    req.on('timeout', () => req.destroy(new EngineError(`Délai dépassé pour ${route}`)));
    req.on('error', reject);
    if (payload) req.write(payload);
    req.end();
  });
}

/**
 * Demarre le moteur pour un workspace et attend l'adresse annoncee par server.py.
 * @param {{python: string, engineRoot: string, workspace: string, log?: (line: string) => void}} options
 */
async function start(options) {
  const log = options.log || (() => {});
  const engineRoot = checkEngineRoot(options.engineRoot);
  if (!options.workspace || !fs.statSync(options.workspace, {throwIfNoEntry: false})?.isDirectory()) {
    throw new EngineError('Aucun dossier de workspace ouvert : ouvrir un dossier avant de lancer Forge.');
  }
  const workspace = fs.realpathSync(options.workspace);
  const writeRoot = path.dirname(workspace);
  if (writeRoot === workspace) throw new EngineError('Workspace à la racine du système : ouvrir un sous-dossier.');
  await checkPython(options.python);
  const token = crypto.randomBytes(32).toString('hex');
  const child = spawn(options.python, [path.join(engineRoot, 'server.py'), '--port', '0'], {
    cwd: engineRoot,
    env: Object.assign({}, process.env, {FORGE_SESSION_TOKEN: token, FORGE_WRITE_ROOT: writeRoot}),
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  child.stderr.setEncoding('utf8');
  child.stderr.on('data', text => String(text).split('\n').filter(Boolean).forEach(line => log(line)));
  const port = await new Promise((resolve, reject) => {
    let buffer = '';
    const fail = message => { child.kill('SIGKILL'); reject(new EngineError(message)); };
    const timer = setTimeout(() => fail('Le moteur ne répond pas (démarrage trop long).'), START_TIMEOUT_MS);
    child.on('error', error => { clearTimeout(timer); fail(`Démarrage impossible : ${error.message}`); });
    child.on('exit', code => { clearTimeout(timer); reject(new EngineError(`Le moteur s'est arrêté au démarrage (code ${code}).`)); });
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', text => {
      buffer += text;
      const newline = buffer.indexOf('\n');
      if (newline < 0) return;
      clearTimeout(timer);
      child.removeAllListeners('exit');
      const match = buffer.slice(0, newline).trim().match(ADDRESS);
      if (!match) { fail(`Adresse du moteur illisible : ${buffer.slice(0, newline).trim().slice(0, 80)}`); return; }
      resolve(Number(match[1]));
    });
  });
  const engine = new Engine(child, port, token, log);
  try {
    const version = await engine.request('GET', '/api/version');
    if (version.status !== 200 || !version.body || version.body.contract !== CONTRACT) {
      throw new EngineError(`Contrat du moteur incompatible : ${JSON.stringify(version.body).slice(0, 80)} (attendu ${CONTRACT}). Mettre à jour Forge ou l'extension.`);
    }
  } catch (error) {
    await engine.stop();
    throw error instanceof EngineError ? error : new EngineError(`Moteur injoignable : ${error.message}`);
  }
  engine.workspace = workspace;
  log(`Moteur démarré sur 127.0.0.1:${port} (contrat ${CONTRACT}), destination imposée : ${workspace}`);
  return engine;
}

class Engine {
  /** @param {import('node:child_process').ChildProcess} child */
  constructor(child, port, token, log) {
    this.child = child;
    this.port = port;
    this.token = token;
    this.log = log;
    /** @type {string} workspace reel (liens resolus), seule destination relayee par la passerelle */
    this.workspace = '';
    this.exited = new Promise(resolve => child.once('exit', code => resolve(code)));
  }

  get running() {
    return this.child.exitCode === null && this.child.signalCode === null;
  }

  request(method, route, body) {
    if (!this.running) return Promise.reject(new EngineError('Le moteur est arrêté.'));
    return request(this.port, this.token, method, route, body);
  }

  /** Arret propre (SIGTERM), puis force apres le delai. */
  async stop() {
    if (!this.running) return;
    this.child.kill('SIGTERM');
    const timer = setTimeout(() => this.child.kill('SIGKILL'), STOP_TIMEOUT_MS);
    await this.exited;
    clearTimeout(timer);
    this.log('Moteur arrêté.');
  }
}

module.exports = {start, checkPython, checkEngineRoot, EngineError, CONTRACT};
