// @ts-check
'use strict';
// Vue laterale « Forge » (LT01-04) : questionnaire compact, apercu du plan et diagnostics dans une vue integree
// sans acces reseau (CSP sans connect-src). Les requetes passent par la passerelle (bridge.js) et le moteur.

const vscode = require('vscode');
const {handle} = require('./bridge');

const VIEW_ID = 'forge.panel';

function html(webview, media) {
  const asset = name => webview.asWebviewUri(vscode.Uri.joinPath(media, name));
  const csp = [`default-src 'none'`, `style-src ${webview.cspSource}`, `script-src ${webview.cspSource}`].join('; ');
  return `<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${csp}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="${asset('panel.css')}">
<title>Forge-my-Project</title>
</head>
<body>
<main id="forge" aria-live="off"><p id="status" role="status">Chargement du catalogue…</p></main>
<script src="${asset('model.js')}"></script>
<script src="${asset('panel.js')}"></script>
</body>
</html>`;
}

class ForgePanel {
  /**
   * @param {import('vscode').ExtensionContext} context
   * @param {() => Promise<any>} getEngine
   * @param {{workspace?: (engine: any) => string, confirm?: (body: any) => Promise<boolean>, preview?: (message: any) => Promise<boolean>,
   *          copy?: (text: string) => Promise<void>}} [options]
   */
  constructor(context, getEngine, options = {}) {
    this.media = vscode.Uri.joinPath(context.extensionUri, 'media');
    this.getEngine = getEngine;
    this.options = options;
  }

  /** @param {import('vscode').WebviewView} view */
  resolveWebviewView(view) {
    view.webview.options = {enableScripts: true, localResourceRoots: [this.media]};
    view.webview.html = html(view.webview, this.media);
    view.webview.onDidReceiveMessage(async message => {
      // Apercu et diff (LT01-05) : documents virtuels en lecture seule, chemin controle par preview.js.
      if (message && (message.type === 'show' || message.type === 'diff')) {
        if (this.options.preview) await this.options.preview(message);
        return;
      }
      // Copie de la commande de protection de branche (LT01-06) : texte borne, jamais execute.
      if (message && message.type === 'copy') {
        if (this.options.copy && typeof message.text === 'string' && message.text.length <= 20000) await this.options.copy(message.text);
        return;
      }
      const reply = await handle(message, this.getEngine, this.options);
      if (reply) view.webview.postMessage(reply);
    });
  }
}

module.exports = {ForgePanel, VIEW_ID, html};
