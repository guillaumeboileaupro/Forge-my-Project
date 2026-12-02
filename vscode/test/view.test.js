'use strict';
// Vue laterale (LT01-04) : modele du questionnaire avec le vrai catalogue, passerelle limitee aux routes en
// lecture, page de la vue integree sans acces reseau. La recette dans VS Code reel est LT01-07.

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const Module = require('node:module');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const Model = require('../media/model');
const {handle, ROUTES} = require('../src/bridge');

const REPO = path.resolve(__dirname, '..', '..');
const PYTHON = process.env.FORGE_TEST_PYTHON || 'python3';
const CATALOG = JSON.parse(execFileSync(PYTHON, ['-c',
  'import json, sys; sys.path.insert(0, "."); from forge import web; print(web.catalog_payload()[1].decode())'], {cwd: REPO}));

// --- Modele ----------------------------------------------------------------------------
test('dependent technologies are offered only when their prerequisites are chosen, and pruned otherwise', () => {
  const answers = Model.blankAnswers(CATALOG);
  const pytest = CATALOG.technologies.find(item => item.id === 'pytest');
  assert.equal(Model.available(CATALOG, answers, pytest), false);
  answers.technologies = ['python', 'pytest'];
  assert.equal(Model.available(CATALOG, answers, pytest), true);
  assert.deepEqual(Model.prune(CATALOG, answers), []);
  assert.ok(answers.versions.python, 'version par defaut completee');
  answers.technologies = ['pytest'];
  assert.deepEqual(Model.prune(CATALOG, answers), ['Pytest'.replace('Pytest', pytest.name)]);
  assert.deepEqual(answers.technologies, []);
  assert.deepEqual(answers.versions, {});
});

test('the configuration matches the engine schema and the gaps are listed until it is complete', () => {
  const answers = Model.blankAnswers(CATALOG);
  assert.equal(Model.missing(CATALOG, answers).length, 4);
  Object.assign(answers, {name: 'demo-vue', project_type: 'cli', technologies: ['python'], agents: ['claude']});
  Model.prune(CATALOG, answers);
  assert.deepEqual(Model.missing(CATALOG, answers), []);
  const config = Model.config(answers);
  assert.equal(config.schema_version, 1);
  assert.deepEqual(Object.keys(config).sort(), ['agents', 'architecture', 'description', 'external_skills', 'mcp_servers',
    'name', 'options', 'project_type', 'schema_version', 'security', 'technologies', 'versions']);
  config.technologies.push('rust');
  assert.deepEqual(answers.technologies, ['python']); // copie independante
});

test('saved view state is restored field by field and never trusted', () => {
  const restored = Model.restore(CATALOG, {name: 'demo', technologies: ['pytest', 42, 'python'], versions: {python: 1},
                                          security: 'aucune', agents: 'claude', extra: 'ignore'});
  assert.equal(restored.name, 'demo');
  assert.deepEqual(restored.technologies, ['pytest', 'python']); // ordre conserve, valeurs non textuelles retirees
  assert.equal(typeof restored.versions.python, 'string');
  assert.equal(restored.security, CATALOG.security_levels[0]);
  assert.deepEqual(restored.agents, []);
  assert.equal('extra' in restored, false);
  assert.deepEqual(Model.restore(CATALOG, null), Object.assign(Model.blankAnswers(CATALOG), {}));
});

// --- Passerelle ------------------------------------------------------------------------
function fakeEngine(log) {
  return {request: async (method, route, body) => { log.push([method, route, body]); return {status: 200, body: {ok: true}}; }};
}

test('the bridge relays only the read routes, with the engine started on demand', async () => {
  const log = [];
  let starts = 0;
  const getEngine = async () => { starts += 1; return fakeEngine(log); };
  assert.deepEqual(Object.keys(ROUTES).sort(), ['answers', 'apply', 'catalog', 'compare', 'plan', 'profiles', 'protection',
    'skillsSearch', 'skillsVerify', 'validate']);
  const ok = await handle({type: 'request', id: 1, route: 'plan', body: {config: {}}}, getEngine);
  assert.deepEqual(ok, {type: 'reply', id: 1, ok: true, status: 200, body: {ok: true}});
  assert.deepEqual(log, [['POST', '/api/plan', {config: {}}]]);
  for (const route of ['write', 'archive', '__proto__', 'constructor', 'toString', undefined]) {
    const refused = await handle({type: 'request', id: 2, route}, getEngine);
    assert.equal(refused.ok, false, String(route));
    assert.match(refused.error, /non autorisée/);
  }
  assert.equal((await handle({type: 'request', id: 3, route: 'plan'}, getEngine)).ok, false); // sans corps
  for (const message of [null, 'x', {type: 'other', id: 1}, {type: 'request', id: '1', route: 'catalog'}]) {
    assert.equal(await handle(message, getEngine), null);
  }
  assert.equal(starts, 1);
  assert.equal(log.length, 1);
});

test('compare and apply always target the workspace, never a destination chosen by the view', async () => {
  const log = [];
  const getEngine = async () => fakeEngine(log);
  const options = {workspace: () => '/espace/projet', confirm: async () => true};
  const compared = await handle({type: 'request', id: 1, route: 'compare', body: {config: {}, files: {}}}, getEngine, options);
  assert.equal(compared.ok, true);
  assert.deepEqual(log.at(-1), ['POST', '/api/write/compare', {config: {}, files: {}, destination: '/espace/projet'}]);
  const forced = await handle({type: 'request', id: 2, route: 'compare', body: {destination: '/etc'}}, getEngine, options);
  assert.match(forced.error, /fixée par l'extension/);
  const noWorkspace = await handle({type: 'request', id: 3, route: 'compare', body: {}}, getEngine, {workspace: () => ''});
  assert.match(noWorkspace.error, /Aucun dossier de workspace/);
  assert.equal(log.length, 1);
});

test('the destination is the real workspace of the engine actually used, read after it started', async () => {
  const log = [];
  const order = [];
  const engine = Object.assign(fakeEngine(log), {workspace: '/reel/projet'});
  const getEngine = async () => { order.push('start'); return engine; };
  const workspace = used => { order.push('workspace'); return used.workspace; };
  const reply = await handle({type: 'request', id: 1, route: 'compare', body: {config: {}}}, getEngine, {workspace});
  assert.equal(reply.ok, true);
  assert.deepEqual(order, ['start', 'workspace']);
  assert.equal(log[0][2].destination, '/reel/projet');
  const failing = await handle({type: 'request', id: 2, route: 'apply', body: {confirm: true}},
    async () => { throw new Error('Démarrage interrompu'); }, {workspace, confirm: async () => true});
  assert.deepEqual([failing.ok, failing.error], [false, 'Démarrage interrompu']); // aucune ecriture sans moteur
  assert.equal(log.length, 1);
});

test('apply needs confirm in the request and the modal confirmation of VS Code', async () => {
  const log = [];
  const getEngine = async () => fakeEngine(log);
  const body = {config: {}, files: {'a.txt': 'x'}, token: 't', decisions: {}, confirm: true};
  const asked = [];
  const confirm = answer => async request => { asked.push(request); return answer; };
  const refused = await handle({type: 'request', id: 1, route: 'apply', body}, getEngine, {workspace: () => '/w', confirm: confirm(false)});
  assert.deepEqual([refused.ok, refused.cancelled], [false, true]);
  assert.equal(asked[0].destination, '/w'); // la confirmation voit la destination reelle
  const unconfirmed = await handle({type: 'request', id: 2, route: 'apply', body: Object.assign({}, body, {confirm: false})},
    getEngine, {workspace: () => '/w', confirm: confirm(true)});
  assert.equal(unconfirmed.cancelled, true);
  const missingDialog = await handle({type: 'request', id: 3, route: 'apply', body}, getEngine, {workspace: () => '/w'});
  assert.equal(missingDialog.cancelled, true);
  assert.equal(log.length, 0); // rien n'atteint le moteur sans double confirmation
  const accepted = await handle({type: 'request', id: 4, route: 'apply', body}, getEngine, {workspace: () => '/w', confirm: confirm(true)});
  assert.equal(accepted.ok, true);
  assert.deepEqual(log, [['POST', '/api/write/apply', Object.assign({}, body, {destination: '/w'})]]);
});

test('an engine failure becomes a readable reply', async () => {
  const reply = await handle({type: 'request', id: 7, route: 'catalog'}, async () => { throw new Error('Python introuvable'); });
  assert.deepEqual(reply, {type: 'reply', id: 7, ok: false, error: 'Python introuvable'});
});

// --- Page de la vue integree -------------------------------------------------------------
function loadPanel() {
  const vscode = {Uri: {joinPath: (base, ...parts) => ({fsPath: path.join(base.fsPath, ...parts)})}};
  const original = Module._load;
  Module._load = function load(request, ...rest) { return request === 'vscode' ? vscode : original.call(this, request, ...rest); };
  try {
    delete require.cache[require.resolve('../src/panel')];
    return require('../src/panel');
  } finally {
    Module._load = original;
  }
}

test('the view page has no network access and loads only the extension scripts', async () => {
  const {ForgePanel, html} = loadPanel();
  const webview = {cspSource: 'vscode-resource:', asWebviewUri: uri => `vscode-resource:${uri.fsPath}`,
                   posted: [], postMessage(message) { this.posted.push(message); },
                   onDidReceiveMessage(listener) { this.listener = listener; }};
  const page = html(webview, {fsPath: '/ext/media'});
  const csp = page.match(/Content-Security-Policy" content="([^"]+)"/)[1];
  assert.equal(csp, "default-src 'none'; style-src vscode-resource:; script-src vscode-resource:");
  assert.doesNotMatch(page, /<script>|\sstyle=|\son[a-z]+=/); // aucun script, style ni gestionnaire inline
  assert.deepEqual([...page.matchAll(/<script src="([^"]+)"/g)].map(m => m[1]),
                   ['vscode-resource:/ext/media/model.js', 'vscode-resource:/ext/media/panel.js']);
  // Messages de la vue relayes par la passerelle.
  const panel = new ForgePanel({extensionUri: {fsPath: '/ext'}}, async () => fakeEngine([]));
  panel.resolveWebviewView({webview});
  assert.deepEqual(webview.options, {enableScripts: true, localResourceRoots: [{fsPath: '/ext/media'}]});
  await webview.listener({type: 'request', id: 4, route: 'catalog'});
  assert.deepEqual(webview.posted, [{type: 'reply', id: 4, ok: true, status: 200, body: {ok: true}}]);
});

test('the view scripts never reach the network nor inject HTML', () => {
  for (const name of ['panel.js', 'model.js']) {
    const source = fs.readFileSync(path.join(REPO, 'vscode', 'media', name), 'utf8');
    assert.doesNotMatch(source, /fetch\(|XMLHttpRequest|WebSocket|innerHTML|outerHTML|insertAdjacentHTML|eval\(|new Function/, name);
    // Seul lien externe : l'examen d'un skill sur GitHub au commit approuve (navigation ouverte par VS Code).
    assert.deepEqual([...source.matchAll(/https?:\/\/[^/`'"]+/g)].map(m => m[0]), name === 'panel.js' ? ['https://github.com'] : [], name);
  }
});

test('skill approvals are restored only with the five exact text fields', () => {
  const good = {repository: 'owner/skills', commit: 'a'.repeat(40), path: 'skills', name: 'demo', digest: 'sha256:' + 'b'.repeat(64)};
  const restored = Model.restore(CATALOG, {external_skills: [good, Object.assign({}, good, {extra: 'x'}), {name: 'x'},
    Object.assign({}, good, {commit: 42}), 'texte']});
  assert.deepEqual(restored.external_skills, [good]);
  assert.notEqual(restored.external_skills[0], good); // copie
  assert.deepEqual(Model.config(restored).external_skills, [good]);
  assert.equal(Model.skillKey(good), 'owner/skills|skills|demo|' + 'a'.repeat(40));
});
