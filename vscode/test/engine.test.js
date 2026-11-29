'use strict';
// Moteur de l'extension (LT01-03) avec le vrai server.py : port libre, jeton, racine d'ecriture, contrat, arret.
// Python : FORGE_TEST_PYTHON (3.11+), sinon python3. Dossiers temporaires dans `.tmp-vscode-test-*` du depot.

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {start, checkPython, checkEngineRoot, EngineError, CONTRACT} = require('../src/engine');

const REPO = path.resolve(__dirname, '..', '..');
const PYTHON = process.env.FORGE_TEST_PYTHON || 'python3';

function sandbox(t) {
  const dir = fs.mkdtempSync(path.join(REPO, '.tmp-vscode-test-'));
  t.after(() => fs.rmSync(dir, {recursive: true, force: true}));
  return dir;
}

test('starts the engine on a free loopback port with a session token, the workspace parent as write root', async t => {
  const workspace = sandbox(t);
  const lines = [];
  const engine = await start({python: PYTHON, engineRoot: REPO, workspace, log: line => lines.push(line)});
  t.after(() => engine.stop());
  assert.ok(engine.port > 0 && engine.port !== 8765);
  assert.equal(engine.token.length, 64);
  const version = await engine.request('GET', '/api/version');
  assert.deepEqual(version.body, {ok: true, contract: CONTRACT});
  // Racine d'ecriture : le parent du workspace (le moteur refuse la racine elle-meme comme destination).
  const browse = await engine.request('POST', '/api/destination/browse', {});
  assert.equal(browse.status, 200);
  assert.equal(browse.body.root, path.dirname(fs.realpathSync(workspace)));
  assert.equal(engine.workspace, fs.realpathSync(workspace));
  assert.ok(lines.some(line => line.includes('destination imposée')));
});

test('the session token is required by the engine started by the extension', async t => {
  const engine = await start({python: PYTHON, engineRoot: REPO, workspace: sandbox(t)});
  t.after(() => engine.stop());
  const genuine = engine.token;
  engine.token = 'x'.repeat(64);
  const refused = await engine.request('POST', '/api/destination/browse', {});
  assert.equal(refused.status, 403);
  engine.token = genuine;
  assert.equal((await engine.request('POST', '/api/destination/browse', {})).status, 200);
});

test('stop terminates the process and later requests are refused', async t => {
  const engine = await start({python: PYTHON, engineRoot: REPO, workspace: sandbox(t)});
  await engine.stop();
  assert.equal(engine.running, false);
  await assert.rejects(engine.request('GET', '/api/version'), EngineError);
  await engine.stop(); // idempotent
});

test('an incompatible contract stops the engine and explains it', async t => {
  const fake = sandbox(t);
  fs.writeFileSync(path.join(fake, 'server.py'), [
    'import http.server, json, sys',
    'class H(http.server.BaseHTTPRequestHandler):',
    '    def do_GET(self):',
    '        body = json.dumps({"ok": True, "contract": 99}).encode()',
    '        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)',
    '    def log_message(self, *args): pass',
    's = http.server.HTTPServer(("127.0.0.1", 0), H)',
    'print("http://127.0.0.1:%d" % s.server_address[1], flush=True)',
    's.serve_forever()',
  ].join('\n'));
  await assert.rejects(start({python: PYTHON, engineRoot: fake, workspace: fake}),
    error => error instanceof EngineError && /incompatible/.test(error.message));
});

test('an engine that exits or prints garbage at start-up is reported', async t => {
  const fake = sandbox(t);
  fs.writeFileSync(path.join(fake, 'server.py'), 'import sys\nsys.exit(3)\n');
  await assert.rejects(start({python: PYTHON, engineRoot: fake, workspace: fake}), /arrêté au démarrage \(code 3\)/);
  fs.writeFileSync(path.join(fake, 'server.py'), 'print("pas une adresse", flush=True)\nimport time\ntime.sleep(30)\n');
  await assert.rejects(start({python: PYTHON, engineRoot: fake, workspace: fake}), /Adresse du moteur illisible/);
});

test('missing or old Python, missing engine and missing workspace are explicit errors', async t => {
  const dir = sandbox(t);
  await assert.rejects(checkPython(path.join(dir, 'absent-python')), /Python introuvable/);
  const old = path.join(dir, 'old-python');
  fs.writeFileSync(old, '#!/bin/sh\necho 3.9\n', {mode: 0o755});
  await assert.rejects(checkPython(old), /3\.9 trop ancien/);
  assert.throws(() => checkEngineRoot(dir), /Moteur Forge introuvable/);
  assert.throws(() => checkEngineRoot(''), /non configuré/);
  await assert.rejects(start({python: PYTHON, engineRoot: REPO, workspace: path.join(dir, 'absent')}), /Aucun dossier de workspace/);
  await assert.rejects(start({python: PYTHON, engineRoot: REPO, workspace: '/'}), /racine du système/);
});
