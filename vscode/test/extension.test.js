'use strict';
// Activation de l'extension (LT01-03) avec une API VS Code simulee : commandes enregistrees, demarrage
// du vrai moteur dans le workspace, etat, arret a la desactivation. La recette dans VS Code reel est LT01-07.

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const Module = require('node:module');
const path = require('node:path');

const REPO = path.resolve(__dirname, '..', '..');
const PYTHON = process.env.FORGE_TEST_PYTHON || 'python3';

function fakeVscode(workspace, settings) {
  const commands = new Map();
  const messages = [];
  const output = [];
  const views = new Map();
  return {
    commands: {registerCommand: (id, run) => { commands.set(id, run); return {dispose() {}}; },
               executeCommand: id => { messages.push(['execute', id]); }},
    Uri: {joinPath: (base, ...parts) => ({fsPath: path.join(base.fsPath, ...parts)})},
    EventEmitter: class { constructor() { this.event = () => ({dispose() {}}); } fire() {} },
    window: {
      registerWebviewViewProvider: (id, provider) => { views.set(id, provider); return {dispose() {}}; },
      createOutputChannel: () => ({appendLine: line => output.push(line), dispose() {}}),
      showInformationMessage: text => { messages.push(['info', text]); },
      showErrorMessage: text => { messages.push(['error', text]); },
    },
    workspace: {
      workspaceFolders: workspace ? [{uri: {fsPath: workspace}}] : [],
      getConfiguration: () => ({get: (key, fallback) => (key in settings ? settings[key] : fallback)}),
      onDidChangeWorkspaceFolders: () => ({dispose() {}}),
      registerTextDocumentContentProvider: () => ({dispose() {}}),
    },
    commandsMap: commands, messages, output, views,
  };
}

function loadExtension(vscode) {
  const original = Module._load;
  Module._load = function load(request, ...rest) {
    return request === 'vscode' ? vscode : original.call(this, request, ...rest);
  };
  try {
    delete require.cache[require.resolve('../src/extension')];
    return require('../src/extension');
  } finally {
    Module._load = original;
  }
}

test('activation registers the commands, starts the engine in the workspace and stops it on deactivation', async t => {
  const workspace = fs.mkdtempSync(path.join(REPO, '.tmp-vscode-test-'));
  t.after(() => fs.rmSync(workspace, {recursive: true, force: true}));
  const vscode = fakeVscode(workspace, {pythonPath: PYTHON, enginePath: REPO});
  const extension = loadExtension(vscode);
  const context = {subscriptions: [], extensionPath: path.join(REPO, 'vscode'), extensionUri: {fsPath: path.join(REPO, 'vscode')}};
  extension.activate(context);
  assert.deepEqual([...vscode.commandsMap.keys()].sort(), ['forge.open', 'forge.start', 'forge.status', 'forge.stop']);
  assert.deepEqual([...vscode.views.keys()], ['forge.panel']);
  await vscode.commandsMap.get('forge.open')();
  assert.deepEqual(vscode.messages.at(-1), ['execute', 'forge.panel.focus']);
  assert.equal(await vscode.commandsMap.get('forge.status')(), false);
  const port = await vscode.commandsMap.get('forge.start')();
  assert.ok(port > 0);
  assert.equal(await vscode.commandsMap.get('forge.start')(), port); // deja demarre : meme moteur
  assert.equal(await vscode.commandsMap.get('forge.status')(), true);
  assert.ok(vscode.messages.some(([kind, text]) => kind === 'info' && text.includes(workspace)));
  await extension.deactivate();
  assert.equal(await vscode.commandsMap.get('forge.status')(), false);
});

test('without a workspace or with an old Python the user gets an explicit error', async t => {
  const dir = fs.mkdtempSync(path.join(REPO, '.tmp-vscode-test-'));
  t.after(() => fs.rmSync(dir, {recursive: true, force: true}));
  for (const [workspace, settings, expected] of [
    [null, {pythonPath: PYTHON, enginePath: REPO}, /Aucun dossier de workspace/],
    [dir, {pythonPath: path.join(dir, 'absent-python'), enginePath: REPO}, /Python introuvable/],
    [dir, {pythonPath: PYTHON, enginePath: dir}, /Moteur Forge introuvable/],
  ]) {
    const vscode = fakeVscode(workspace, settings);
    const extension = loadExtension(vscode);
    extension.activate({subscriptions: [], extensionPath: path.join(dir, 'extension'), extensionUri: {fsPath: path.join(dir, 'extension')}});
    assert.equal(await vscode.commandsMap.get('forge.start')(), null);
    assert.match(vscode.messages.at(-1)[1], expected);
    assert.equal(vscode.messages.at(-1)[0], 'error');
    await extension.deactivate();
  }
});

test('the default engine path is the parent repository during development', async t => {
  const workspace = fs.mkdtempSync(path.join(REPO, '.tmp-vscode-test-'));
  t.after(() => fs.rmSync(workspace, {recursive: true, force: true}));
  const vscode = fakeVscode(workspace, {pythonPath: PYTHON});  // forge.enginePath non regle
  const extension = loadExtension(vscode);
  extension.activate({subscriptions: [], extensionPath: path.join(REPO, 'vscode'), extensionUri: {fsPath: path.join(REPO, 'vscode')}});
  assert.ok(await vscode.commandsMap.get('forge.start')() > 0);
  await extension.deactivate();
});
