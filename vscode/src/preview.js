// @ts-check
'use strict';
// Apercu des fichiers prevus dans VS Code (LT01-05) : documents virtuels en lecture seule (schema forge-preview)
// et diff natif avec le fichier du workspace. Le chemin vient de la vue : il est controle ici, jamais suivi
// hors du workspace. Fonctions pures en tete (testees avec Node), integration VS Code dans `register`.

const path = require('node:path');

const SCHEME = 'forge-preview';
const MAX_PREVIEW_BYTES = 262144; // meme borne que le moteur pour un fichier edite (256 Kio)

/** Chemin relatif sur, au format du plan (`a/b.txt`), ou null. */
function safeRelative(candidate) {
  if (typeof candidate !== 'string' || !candidate || candidate.length > 300) return null;
  if (candidate.includes('\\') || candidate.includes('\0') || path.posix.isAbsolute(candidate)) return null;
  const normal = path.posix.normalize(candidate);
  if (normal !== candidate || normal === '.' || normal.split('/').some(part => part === '..' || part === '')) return null;
  return normal;
}

/** Fichier du workspace correspondant, verifie sous la racine du workspace. */
function workspaceFile(workspace, relative) {
  const target = path.resolve(workspace, relative);
  return target.startsWith(path.resolve(workspace) + path.sep) ? target : null;
}

/**
 * Enregistre le fournisseur de documents virtuels et retourne le traitement des messages show/diff.
 * @param {any} vscode API VS Code
 * @param {() => string} workspace
 */
function register(vscode, workspace) {
  const contents = new Map();
  const changed = new vscode.EventEmitter();
  const provider = vscode.workspace.registerTextDocumentContentProvider(SCHEME, {
    onDidChange: changed.event,
    provideTextDocumentContent: uri => contents.get(uri.path) || '',
  });

  async function handle(message) {
    const relative = safeRelative(message.path);
    if (!relative || typeof message.content !== 'string' || Buffer.byteLength(message.content) > MAX_PREVIEW_BYTES) return false;
    const uri = vscode.Uri.from({scheme: SCHEME, path: `/${relative}`});
    contents.set(uri.path, message.content);
    changed.fire(uri);
    if (message.type === 'show') {
      await vscode.window.showTextDocument(uri, {preview: true});
      return true;
    }
    const root = workspace();
    const local = root ? workspaceFile(root, relative) : null;
    if (!local) return false;
    await vscode.commands.executeCommand('vscode.diff', vscode.Uri.file(local), uri,
      `${relative} : workspace ↔ proposé par Forge`);
    return true;
  }

  return {provider, handle, contents};
}

module.exports = {SCHEME, safeRelative, workspaceFile, register, MAX_PREVIEW_BYTES};
