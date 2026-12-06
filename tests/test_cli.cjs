'use strict';

const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { test } = require('node:test');
const { buildArguments, findPython } = require('../bin/full-project-context.cjs');

const CLI = path.join(__dirname, '..', 'bin', 'full-project-context.cjs');

function fixture(t) {
  const temporaryRoot = fs.realpathSync.native(os.tmpdir());
  const root = fs.mkdtempSync(path.join(temporaryRoot, 'full-context-cli-'));
  t.after(() => {
    const resolved = fs.realpathSync.native(root);
    assert.equal(path.dirname(resolved), temporaryRoot);
    assert.ok(path.basename(resolved).startsWith('full-context-cli-'));
    fs.rmSync(resolved, { recursive: true, force: true });
  });
  return root;
}

function invoke(cwd, args, env = {}) {
  return spawnSync(process.execPath, [CLI, ...args], {
    cwd, encoding: 'utf8', env: { ...process.env, ...env }, windowsHide: true,
  });
}

test('project install defaults to the caller directory and forwards spaced paths literally', () => {
  assert.deepEqual(buildArguments(['install'], '/project with spaces', {}), ['init', '--root', '/project with spaces']);
  assert.deepEqual(buildArguments(['check', '--root=/somewhere else', '--strict-tokens'], '/ignored', {}),
    ['check', '--root=/somewhere else', '--strict-tokens']);
});

test('global install honors CODEX_HOME and explicit destination', () => {
  assert.deepEqual(buildArguments(['install-global'], '/project', { CODEX_HOME: '/custom codex' }),
    ['install', '--destination', path.join('/custom codex', 'skills', 'full-project-context')]);
  assert.deepEqual(buildArguments(['install-global', '--destination', '/chosen/full-project-context'], '/project', {}),
    ['install', '--destination', '/chosen/full-project-context']);
});

test('Python detection skips missing or outdated interpreters', () => {
  const calls = [];
  const found = findPython({}, 'win32', (executable, args, options) => {
    calls.push({ executable, args, options });
    return { status: calls.length === 3 ? 0 : 1 };
  });
  assert.equal(found.executable, 'python3');
  assert.equal(calls[0].executable, 'py');
  assert.equal(calls[0].args[0], '-3');
  assert.ok(calls.every((call) => call.options.shell === false));
});

test('an explicit Python override is passed as an executable and never falls back', () => {
  let calls = 0;
  assert.throws(() => findPython({ FULL_PROJECT_CONTEXT_PYTHON: '/python with spaces' }, 'linux', (executable) => {
    calls++;
    assert.equal(executable, '/python with spaces');
    return { status: 1 };
  }), /Python 3.10/);
  assert.equal(calls, 1);
});

test('help and version work without Python; invalid commands do not mutate a project', (t) => {
  const root = fixture(t);
  const env = { FULL_PROJECT_CONTEXT_PYTHON: path.join(root, 'missing-python') };
  for (const option of ['--help', '--version']) {
    const result = invoke(root, [option], env);
    assert.equal(result.status, 0, result.stderr);
    assert.ok(result.stdout.trim());
  }
  const invalid = invoke(root, ['not-a-command'], env);
  assert.equal(invalid.status, 2);
  assert.match(invalid.stderr, /Unknown command/);
  assert.deepEqual(fs.readdirSync(root), []);
});

test('a missing Python interpreter returns an actionable error without writes', (t) => {
  const root = fixture(t);
  const result = invoke(root, ['install'], { FULL_PROJECT_CONTEXT_PYTHON: path.join(root, 'missing-python') });
  assert.equal(result.status, 2);
  assert.match(result.stderr, /Python 3.10/);
  assert.deepEqual(fs.readdirSync(root), []);
});

test('install, repeat install, check and inventory work in a Unicode project directory', (t) => {
  const root = fixture(t);
  const project = path.join(root, 'dự án mẫu');
  fs.mkdirSync(project);
  const install = invoke(project, ['install']);
  assert.equal(install.status, 0, install.stderr);
  assert.ok(fs.existsSync(path.join(project, '.agents/skills/full-project-context/scripts/contextctl.py')));
  const memory = path.join(project, '.ai-context/02-business-logic.md');
  const confirmed = '- USER-CONFIRMED: refunds require review.\n';
  fs.writeFileSync(memory, confirmed);
  const again = invoke(project, ['install']);
  assert.equal(again.status, 0, again.stderr);
  assert.deepEqual(JSON.parse(again.stdout).changed, []);
  assert.equal(fs.readFileSync(memory, 'utf8'), confirmed);
  for (const command of ['check', 'inventory']) {
    const result = invoke(project, [command]);
    assert.equal(result.status, 0, result.stderr);
    assert.equal(JSON.parse(result.stdout).root, fs.realpathSync.native(project));
  }
});

test('a conflicting installed skill aborts without creating memory', (t) => {
  const root = fixture(t);
  const target = path.join(root, '.agents/skills/full-project-context/SKILL.md');
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.writeFileSync(target, 'User customization\n');
  const result = invoke(root, ['install']);
  assert.equal(result.status, 2);
  assert.match(result.stderr, /Existing skill differs/);
  assert.equal(fs.readFileSync(target, 'utf8'), 'User customization\n');
  assert.equal(fs.existsSync(path.join(root, '.ai-context')), false);
});

test('Python validation failures preserve their exit status', (t) => {
  const root = fixture(t);
  const result = invoke(root, ['check']);
  assert.equal(result.status, 1, result.stderr);
  assert.equal(JSON.parse(result.stdout).errors.filter((message) => message.startsWith('Missing memory')).length, 5);
});
