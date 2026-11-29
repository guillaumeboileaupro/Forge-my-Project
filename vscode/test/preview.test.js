'use strict';
// Apercu et diff (LT01-05) : chemins venus de la vue controles, documents virtuels en lecture seule,
// diff avec le fichier du workspace uniquement sous sa racine.

const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {safeRelative, workspaceFile, register, SCHEME, MAX_PREVIEW_BYTES} = require('../src/preview');

test('only clean relative paths from the plan are accepted', () => {
  for (const good of ['README.md', 'src/demo/__init__.py', '.github/workflows/ci.yml']) assert.equal(safeRelative(good), good);
  for (const bad of ['', '/etc/passwd', '../x', 'a/../../x', 'a//b', './a', 'a/./b', 'a\\b', 'a\0b', 'a/', 42, null, 'x'.repeat(301)]) {
    assert.equal(safeRelative(bad), null, String(bad));
  }
  assert.equal(workspaceFile('/w', 'a/b.txt'), path.join('/w', 'a', 'b.txt'));
  assert.equal(workspaceFile('/w', '../x'), null);
});

function fakeVscode() {
  const calls = [];
  const vscode = {
    EventEmitter: class { constructor() { this.event = () => ({dispose() {}}); } fire(uri) { calls.push(['fire', uri.path]); } },
    Uri: {from: ({scheme, path: p}) => ({scheme, path: p}), file: p => ({scheme: 'file', path: p})},
    workspace: {registerTextDocumentContentProvider: (scheme, provider) => { vscode.provider = provider; calls.push(['provider', scheme]); return {dispose() {}}; }},
    window: {showTextDocument: async (uri, options) => { calls.push(['show', uri.path, options.preview]); }},
    commands: {executeCommand: async (id, left, right, title) => { calls.push([id, left.path, right.scheme, right.path, title]); }},
  };
  return {vscode, calls};
}

test('show opens a read-only virtual document and diff compares with the workspace file', async () => {
  const {vscode, calls} = fakeVscode();
  const previews = register(vscode, () => '/espace');
  assert.deepEqual(calls[0], ['provider', SCHEME]);
  assert.equal(await previews.handle({type: 'show', path: 'README.md', content: '# Demo'}), true);
  assert.equal(vscode.provider.provideTextDocumentContent({path: '/README.md'}), '# Demo');
  assert.deepEqual(calls.at(-1), ['show', '/README.md', true]);
  assert.equal(await previews.handle({type: 'diff', path: 'a/b.txt', content: 'nouveau'}), true);
  assert.deepEqual(calls.at(-1), ['vscode.diff', path.join('/espace', 'a', 'b.txt'), SCHEME, '/a/b.txt', 'a/b.txt : workspace ↔ proposé par Forge']);
});

test('unsafe paths, oversized contents and diff without workspace are ignored', async () => {
  const {vscode, calls} = fakeVscode();
  const previews = register(vscode, () => '');
  const before = calls.length;
  assert.equal(await previews.handle({type: 'show', path: '../secret', content: 'x'}), false);
  assert.equal(await previews.handle({type: 'show', path: 'a.txt', content: 'x'.repeat(MAX_PREVIEW_BYTES + 1)}), false);
  assert.equal(await previews.handle({type: 'show', path: 'a.txt', content: 42}), false);
  assert.equal(calls.length, before);
  assert.equal(await previews.handle({type: 'diff', path: 'a.txt', content: 'x'}), false); // aucun workspace
});
