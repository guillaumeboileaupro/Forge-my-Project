'use strict';
// Lance la recette VS Code reel (LT01-07) : VS Code installe sur le poste, ecran virtuel (xvfb-run), profil,
// extensions et workspace isoles dans `.tmp-vscode-e2e-*` du depot (jamais le profil de l'utilisateur), autres
// extensions desactivees, variables de liaison a une instance VS Code ouverte retirees. Usage :
//   FORGE_TEST_PYTHON=/chemin/python3.11+ node vscode/e2e/launch.js [--vsix]
// --vsix (LT01-08) : construit le VSIX, l'installe par `code --install-extension` dans le profil isole et joue
// la recette sur l'extension installee (livraison reelle) au lieu du dossier source.
// Variables : FORGE_VSCODE_BINARY (defaut /usr/share/code/code), FORGE_TEST_PYTHON (defaut python3).

const {spawnSync} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

const REPO = path.resolve(__dirname, '..', '..');
const BINARY = process.env.FORGE_VSCODE_BINARY || '/usr/share/code/code';
// Client en ligne de commande (installation d'extension sans ouvrir de fenetre), a cote du binaire graphique.
const CLI = process.env.FORGE_VSCODE_CLI || path.join(path.dirname(BINARY), 'bin', 'code');
const PYTHON = process.env.FORGE_TEST_PYTHON || 'python3';
const TIMEOUT_MS = 180000;

const VSIX_MODE = process.argv.includes('--vsix');

function isolatedEnv(report, home) {
  const env = {};
  for (const [key, value] of Object.entries(process.env)) {
    // Sans cela, la commande rejoindrait l'instance VS Code de l'utilisateur au lieu d'en lancer une isolee.
    if (key.startsWith('VSCODE_') || key.startsWith('ELECTRON_')) continue;
    env[key] = value;
  }
  // HOME isole : VS Code ouvre sinon un stockage partage dans ~/.vscode-shared, hors du depot.
  return Object.assign(env, {FORGE_VSCODE_E2E_REPORT: report, HOME: home});
}

/** Construit le VSIX dans le dossier isole et l'installe dans le profil isole ; renvoie le dossier d'extension de test. */
function installVsix(base, user, extensions, env) {
  const built = spawnSync(PYTHON, [path.join(REPO, 'scripts', 'build_vsix.py'), '--output', path.join(base, 'vsix')],
    {cwd: REPO, encoding: 'utf8'});
  if (built.status !== 0) throw new Error(`construction du VSIX en echec : ${built.stderr}`);
  const vsix = built.stdout.trim().split('\n').pop();
  const installed = spawnSync(CLI, [`--user-data-dir=${user}`, `--extensions-dir=${extensions}`, '--install-extension', vsix],
    {env, encoding: 'utf8', timeout: 60000, killSignal: 'SIGKILL'});
  if (installed.status !== 0) throw new Error(`installation du VSIX en echec (code ${installed.status}, signal ${installed.signal}) : ${String(installed.stderr).slice(-800)}`);
  console.log(`VSIX installe : ${path.basename(vsix)}`);
  // Hote de test minimal : la recette s'execute dans une extension vide, l'extension testee est celle installee.
  const runner = path.join(base, 'runner');
  fs.mkdirSync(runner);
  fs.writeFileSync(path.join(runner, 'package.json'), JSON.stringify({name: 'forge-e2e-runner', publisher: 'forge-local',
    version: '0.0.0', engines: {vscode: '*'}}));
  return runner;
}

function main() {
  for (const required of [BINARY, '/usr/bin/xvfb-run', ...(VSIX_MODE ? [CLI] : [])]) {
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
    const extensions = path.join(base, 'extensions');
    const home = path.join(base, 'home');
    fs.mkdirSync(home);
    const env = isolatedEnv(report, home);
    let development = path.join(REPO, 'vscode');
    if (VSIX_MODE) {
      development = installVsix(base, user, extensions, env);
      env.FORGE_VSCODE_E2E_INSTALLED = extensions; // la suite verifie que l'extension testee vient du VSIX
    }
    // Profil isole : en mode VSIX, seule l'extension installee s'y trouve, d'ou l'absence de --disable-extensions.
    const args = ['-a', BINARY, `--extensionDevelopmentPath=${development}`,
      `--extensionTestsPath=${path.join(REPO, 'vscode', 'e2e', 'suite.js')}`, `--user-data-dir=${user}`,
      `--extensions-dir=${extensions}`, ...(VSIX_MODE ? [] : ['--disable-extensions']), '--disable-gpu', '--no-sandbox',
      '--skip-welcome', '--skip-release-notes', '--disable-workspace-trust', workspace];
    const started = Date.now();
    const result = spawnSync('/usr/bin/xvfb-run', args, {env, encoding: 'utf8', timeout: TIMEOUT_MS});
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
