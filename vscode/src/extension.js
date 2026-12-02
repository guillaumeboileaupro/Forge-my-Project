// @ts-check
'use strict';
// Extension VS Code de Forge-my-Project (LT01-03) : commandes de demarrage, d'arret et d'etat du moteur.
// LT01-04 : vue laterale (questionnaire, apercu, diagnostics). LT01-05 : apercu et diff des fichiers, comparaison
// avec le workspace et ecriture apres confirmation modale (destination toujours le workspace).

const fs = require('node:fs');
const path = require('node:path');
const vscode = require('vscode');
const {start, EngineError} = require('./engine');
const {ForgePanel, VIEW_ID} = require('./panel');
const preview = require('./preview');

/** @type {any} moteur demarre (classe Engine de engine.js) ou null */
let engine = null;
/** @type {Promise<any> | null} demarrage en cours */
let starting = null;
/** Incremente a chaque arret demande : un demarrage commence avant est abandonne (workspace peut-etre change). */
let generation = 0;

/** Dossier du moteur : reglage forge.enginePath, sinon le depot parent en developpement. */
function engineRoot(context) {
  const configured = vscode.workspace.getConfiguration('forge').get('enginePath', '');
  if (configured) return configured;
  const parent = path.resolve(context.extensionPath, '..');
  return fs.existsSync(path.join(parent, 'server.py')) ? parent : '';
}

function workspaceFolder() {
  const folders = vscode.workspace.workspaceFolders || [];
  return folders.length ? folders[0].uri.fsPath : '';
}

async function startEngine(context, output) {
  if (engine && engine.running) return engine;
  if (starting) return starting;
  const launched = generation;
  starting = start({
    python: vscode.workspace.getConfiguration('forge').get('pythonPath', 'python3') || 'python3',
    engineRoot: engineRoot(context),
    workspace: workspaceFolder(),
    log: line => output.appendLine(line),
  }).then(async started => {
    if (launched !== generation) { // arret ou changement de workspace pendant le demarrage
      await started.stop();
      throw new EngineError('Démarrage interrompu (arrêt ou changement de workspace) : relancer.');
    }
    engine = started;
    started.exited.then(code => {
      if (engine === started) engine = null;
      output.appendLine(`Moteur terminé (code ${code}).`);
    });
    return started;
  }).finally(() => { starting = null; });
  return starting;
}

async function stopEngine() {
  generation += 1;
  const current = engine;
  engine = null;
  if (current) await current.stop();
}

/** Confirmation modale de VS Code avant toute ecriture : la vue ne peut pas la contourner. */
async function confirmWrite(body) {
  const files = body.files && typeof body.files === 'object' ? Object.keys(body.files).length : 0;
  const decisions = body.decisions && typeof body.decisions === 'object' ? Object.values(body.decisions) : [];
  const replaced = decisions.filter(item => item && item.action !== 'keep').length;
  const choice = await vscode.window.showWarningMessage(
    `Écrire dans ${body.destination} ? ${files} fichier(s) prévus, ${replaced} remplacement(s) ou fusion(s). `
    + 'Les fichiers remplacés sont sauvegardés dans .forge-backup/ ; rien n\'est écrit hors du workspace.',
    {modal: true}, 'Écrire');
  return choice === 'Écrire';
}

function report(error, output) {
  const message = error instanceof EngineError ? error.message : `Erreur inattendue : ${error && error.message}`;
  output.appendLine(message);
  vscode.window.showErrorMessage(`Forge : ${message}`);
}

/** @param {import('vscode').ExtensionContext} context */
function activate(context) {
  const output = vscode.window.createOutputChannel('Forge-my-Project');
  const previews = preview.register(vscode, workspaceFolder);
  context.subscriptions.push(output, previews.provider,
    vscode.window.registerWebviewViewProvider(VIEW_ID, new ForgePanel(context, () => startEngine(context, output), {
      workspace: started => (started && started.workspace) || '', // workspace reel du moteur utilise
      confirm: body => confirmWrite(body),
      preview: message => previews.handle(message),
      copy: text => vscode.env.clipboard.writeText(text),
    })),
    vscode.commands.registerCommand('forge.open', () => vscode.commands.executeCommand(`${VIEW_ID}.focus`)),
    vscode.commands.registerCommand('forge.start', async () => {
      try {
        const started = await startEngine(context, output);
        vscode.window.showInformationMessage(`Forge : moteur prêt (écriture limitée à ${workspaceFolder()}).`);
        return started.port;
      } catch (error) {
        report(error, output);
        return null;
      }
    }),
    vscode.commands.registerCommand('forge.stop', async () => {
      await stopEngine();
      vscode.window.showInformationMessage('Forge : moteur arrêté.');
    }),
    vscode.commands.registerCommand('forge.status', () => {
      const state = engine && engine.running ? `moteur actif sur le port ${engine.port}` : 'moteur arrêté';
      vscode.window.showInformationMessage(`Forge : ${state}.`);
      return Boolean(engine && engine.running);
    }),
    // Un changement de workspace change la racine d'ecriture : le moteur est arrete, relance a la demande.
    vscode.workspace.onDidChangeWorkspaceFolders(() => stopEngine()),
    {dispose: () => { stopEngine(); }});
}

function deactivate() {
  return stopEngine();
}

module.exports = {activate, deactivate};
