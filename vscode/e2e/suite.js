'use strict';
// Recette dans VS Code reel (LT01-07), executee dans l'hote d'extensions par `--extensionTestsPath` :
// activation, commandes et vue contribuees, moteur demarre dans le workspace ouvert, apercu en lecture seule,
// arret a la commande. Lancee par vscode/e2e/launch.js (profil isole, ecran virtuel). Ecriture : couverte par
// les tests Node et Firefox, la confirmation modale ne pouvant pas etre acceptee sans interaction.

const assert = require('node:assert/strict');
const vscode = require('vscode');

const ID = 'forge-local.forge-my-project';

async function check(name, run, results) {
  const started = Date.now();
  try {
    await run();
    results.push({name, ok: true, ms: Date.now() - started});
  } catch (error) {
    results.push({name, ok: false, ms: Date.now() - started, error: String(error && error.stack || error)});
  }
}

async function run() {
  const results = [];
  const extension = vscode.extensions.getExtension(ID);
  await check('extension presente et activee', async () => {
    assert.ok(extension, 'extension absente');
    await extension.activate();
    assert.equal(extension.isActive, true);
    const installed = process.env.FORGE_VSCODE_E2E_INSTALLED;
    if (installed) { // mode VSIX : l'extension testee est la copie installee, pas le dossier source du depot
      const path = require('node:path');
      assert.ok(extension.extensionPath.startsWith(installed + path.sep), extension.extensionPath);
      assert.equal(extension.packageJSON.version, require(path.join(extension.extensionPath, 'package.json')).version);
    }
  }, results);
  await check('commandes de la palette enregistrees', async () => {
    const commands = await vscode.commands.getCommands(true);
    for (const id of ['forge.open', 'forge.start', 'forge.stop', 'forge.status']) assert.ok(commands.includes(id), id);
  }, results);
  await check('workspace ouvert', async () => {
    assert.equal((vscode.workspace.workspaceFolders || []).length, 1);
  }, results);
  await check('vue laterale ouverte sans erreur', async () => {
    await vscode.commands.executeCommand('forge.open');
  }, results);
  await check('moteur demarre dans le workspace, etat actif', async () => {
    const started = Date.now();
    const port = await vscode.commands.executeCommand('forge.start');
    assert.ok(Number.isInteger(port) && port > 0, `port ${port}`);
    assert.ok(Date.now() - started < 5000, `demarrage du moteur trop lent : ${Date.now() - started} ms (budget 5 s)`);
    assert.equal(await vscode.commands.executeCommand('forge.status'), true);
  }, results);
  await check('apercu forge-preview en lecture seule', async () => {
    const document = await vscode.workspace.openTextDocument(vscode.Uri.from({scheme: 'forge-preview', path: '/README.md'}));
    assert.equal(document.uri.scheme, 'forge-preview');
    await vscode.window.showTextDocument(document);
    // Ce que fait l'utilisateur : la frappe dans l'editeur d'apercu est refusee (editeur en lecture seule).
    const before = document.getText();
    await vscode.commands.executeCommand('type', {text: 'frappe-refusee'});
    assert.equal(document.getText(), before, "l'apercu ne doit pas etre modifiable au clavier");
    assert.equal(document.isDirty, false);
  }, results);
  await check('moteur arrete par la commande', async () => {
    await vscode.commands.executeCommand('forge.stop');
    assert.equal(await vscode.commands.executeCommand('forge.status'), false);
  }, results);
  await check('arret pendant le demarrage : moteur abandonne, jamais reutilise', async () => {
    const pending = vscode.commands.executeCommand('forge.start');
    await vscode.commands.executeCommand('forge.stop');
    assert.equal(await pending, null, 'le demarrage interrompu ne doit pas aboutir');
    assert.equal(await vscode.commands.executeCommand('forge.status'), false);
    const port = await vscode.commands.executeCommand('forge.start'); // relance normale ensuite
    assert.ok(Number.isInteger(port) && port > 0, `port ${port}`);
    await vscode.commands.executeCommand('forge.stop');
  }, results);
  const report = process.env.FORGE_VSCODE_E2E_REPORT;
  if (report) require('node:fs').writeFileSync(report, JSON.stringify({version: vscode.version, results}, null, 2));
  const failed = results.filter(result => !result.ok);
  if (failed.length) throw new Error(`${failed.length} verification(s) en echec : ${failed.map(f => f.name).join(', ')}`);
}

module.exports = {run};
