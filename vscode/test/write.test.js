'use strict';
// Ecriture reelle dans le workspace par la passerelle (LT01-05) : moteur reel, comparaison, double confirmation,
// ecriture, puis conflit conserve. Le moteur refuse toute destination dans le depot Forge : le workspace de test
// est cree sous FORGE_TEST_WRITE_DIR (dossier temporaire de la CI) ; test ignore si la variable est absente.

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {start} = require('../src/engine');
const {handle} = require('../src/bridge');
const Model = require('../media/model');

const REPO = path.resolve(__dirname, '..', '..');
const PYTHON = process.env.FORGE_TEST_PYTHON || 'python3';
const ROOT = process.env.FORGE_TEST_WRITE_DIR;

test('compare, confirm and write into the workspace, then keep a conflicting local file', {skip: !ROOT && 'FORGE_TEST_WRITE_DIR absent'}, async t => {
  const workspace = fs.mkdtempSync(path.join(ROOT, 'forge-vscode-write-'));
  t.after(() => fs.rmSync(workspace, {recursive: true, force: true}));
  const engine = await start({python: PYTHON, engineRoot: REPO, workspace});
  t.after(() => engine.stop());
  let seq = 0;
  const confirmations = [];
  const options = {workspace: () => workspace, confirm: async body => { confirmations.push(body.destination); return true; }};
  const send = (route, body) => handle({type: 'request', id: ++seq, route, body}, async () => engine, options);

  const catalog = (await send('catalog')).body;
  const answers = Object.assign(Model.blankAnswers(catalog), {name: 'demo-ecriture', project_type: 'cli', technologies: ['python'], agents: ['claude']});
  Model.prune(catalog, answers);
  const config = Model.config(answers);
  const plan = (await send('plan', {config})).body;
  const files = plan.contents;
  const ack = plan.unverified && plan.unverified.items.length ? plan.unverified.token : undefined;
  assert.equal((await send('validate', {config, files})).status, 200);

  const first = await send('compare', {config, files});
  assert.equal(first.status, 200, JSON.stringify(first.body).slice(0, 200));
  assert.equal(first.body.summary.conflict, 0);
  const written = await send('apply', {config, files, token: first.body.token, decisions: {}, confirm: true, acknowledge: ack});
  assert.equal(written.status, 200, JSON.stringify(written.body).slice(0, 300));
  assert.deepEqual(confirmations, [workspace]);
  assert.equal(fs.readFileSync(path.join(workspace, 'README.md'), 'utf8'), files['README.md']);

  // Fichier modifie localement : conflit, decision « conserver » respectee.
  fs.writeFileSync(path.join(workspace, 'README.md'), '# Version locale\n');
  const second = await send('compare', {config, files});
  const conflict = second.body.entries.find(entry => entry.path === 'README.md');
  assert.equal(conflict.status, 'conflict');
  const kept = await send('apply', {config, files, token: second.body.token, decisions: {'README.md': {action: 'keep'}}, confirm: true, acknowledge: ack});
  assert.equal(kept.status, 200);
  assert.equal(fs.readFileSync(path.join(workspace, 'README.md'), 'utf8'), '# Version locale\n');
});
