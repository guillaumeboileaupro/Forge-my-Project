'use strict';
// Lance la recette VS Code reel (LT01-07) : VS Code installe sur le poste, ecran virtuel (xvfb-run), profil,
// extensions et workspace isoles dans `.tmp-vscode-e2e-*` du depot (jamais le profil de l'utilisateur), autres
// extensions desactivees, variables de liaison a une instance VS Code ouverte retirees. Usage :
//   FORGE_TEST_PYTHON=/chemin/python3.11+ node vscode/e2e/launch.js
// Variables : FORGE_VSCODE_BINARY (defaut /usr/share/code/code), FORGE_TEST_PYTHON (defaut python3).

const {spawnSync} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

const REPO = path.resolve(__dirname, '..', '..');
const BINARY = process.env.FORGE_VSCODE_BINARY || '/usr/share/code/code';
const PYTHON = process.env.FORGE_TEST_PYTHON || 'python3';
const TIMEOUT_MS = 180000;

function isolatedEnv(report) {
  const env = {};
  for (const [key, value] of Object.entries(process.env)) {
    // Sans cela, la commande rejoindrait l'instance VS Code de l'utilisateur au lieu d'en lancer une isolee.
    if (key.startsWith('VSCODE_') || key.startsWith('ELECTRON_')) continue;
    env[key] = value;
  }
  return Object.assign(env, {FORGE_VSCODE_E2E_REPORT: report});
}

function main() {
  for (const required of [BINARY, '/usr/bin/xvfb-run']) {
    if (!fs.existsSync(required)) {
      console.error(`Recette VS Code impossible : ${required} absent.`);
      return 2;
    }
  }
  const base = fs.mkdtempSync(path.join(REPO, '.tmp-vscode-e2e-'));
  try {
    const user = path.join(base, 'user');
    const workspace = path.join(base, 'workspace');
    fs.mkdirSync(path.join(user, 'User'), {recursive: true});
    fs.mkdirSync(workspace);
    fs.writeFileSync(path.join(user, 'User', 'settings.json'), JSON.stringify({
      'forge.pythonPath': PYTHON, 'forge.enginePath': REPO, 'security.workspace.trust.enabled': false,
      'telemetry.telemetryLevel': 'off', 'update.mode': 'none', 'extensions.autoUpdate': false,
      'workbench.startupEditor': 'none',
    }, null, 2));
    const report = path.join(base, 'report.json');
    const args = ['-a', BINARY, `--extensionDevelopmentPath=${path.join(REPO, 'vscode')}`,
      `--extensionTestsPath=${path.join(REPO, 'vscode', 'e2e', 'suite.js')}`, `--user-data-dir=${user}`,
      `--extensions-dir=${path.join(base, 'extensions')}`, '--disable-extensions', '--disable-gpu', '--no-sandbox',
      '--skip-welcome', '--skip-release-notes', '--disable-workspace-trust', workspace];
    const started = Date.now();
    const result = spawnSync('/usr/bin/xvfb-run', args, {env: isolatedEnv(report), encoding: 'utf8', timeout: TIMEOUT_MS});
    if (!fs.existsSync(report)) {
      console.error(`Aucun rapport (code ${result.status}, signal ${result.signal}).`);
      console.error(String(result.stderr || '').split('\n').slice(-20).join('\n'));
      return 1;
    }
    const {version, results} = JSON.parse(fs.readFileSync(report, 'utf8'));
    console.log(`VS Code ${version} (${Math.round((Date.now() - started) / 1000)} s)`);
    for (const item of results) console.log(`${item.ok ? 'PASS' : 'FAIL'} ${item.name} (${item.ms} ms)${item.ok ? '' : `\n  ${item.error}`}`);
    const failed = results.filter(item => !item.ok).length;
    console.log(`${results.length - failed}/${results.length} verification(s) reussie(s)`);
    return failed || result.status ? 1 : 0;
  } finally {
    if (!process.env.FORGE_KEEP_VSCODE_E2E) fs.rmSync(base, {recursive: true, force: true});
  }
}

process.exitCode = main();
