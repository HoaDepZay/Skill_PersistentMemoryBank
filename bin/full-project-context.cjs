#!/usr/bin/env node
'use strict';

const { spawnSync } = require('node:child_process');
const os = require('node:os');
const path = require('node:path');
const { version } = require('../package.json');

const SCRIPT = path.join(__dirname, '..', 'full-project-context', 'scripts', 'contextctl.py');
const PROBE = 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)';
const HELP = `Full Project Context ${version}

Usage: full-project-context <command> [options]

  install       Install the skill, memory templates and agent rules in this project
  init          Alias for install; also accepts --link-skill <relative-directory>
  inventory     List project files and Git state
  check         Validate the five project memory files
  install-global  Copy the skill to CODEX_HOME/skills (or ~/.codex/skills)

Project commands default to the current directory; use --root <path> to select one.
check accepts --strict-tokens; inventory accepts --limit <number>.
install-global accepts --destination <path> and --project-root <path>.

Examples:
  full-project-context install
  full-project-context check --root ./my-project
  full-project-context install-global

Requires Python 3.10+. Set FULL_PROJECT_CONTEXT_PYTHON to a Python executable
path if automatic detection fails. Installation creates templates; ask your agent
to run /init-context to analyze actual source and populate project knowledge.
`;

function hasOption(args, name) {
  return args.some((argument) => argument === name || argument.startsWith(`${name}=`));
}

function buildArguments(argv, cwd, env) {
  const [command, ...options] = argv;
  if (['install', 'init', 'inventory', 'check'].includes(command)) {
    const result = [command === 'install' ? 'init' : command, ...options];
    if (!hasOption(options, '--root')) result.push('--root', cwd);
    return result;
  }
  if (command === 'install-global') {
    const result = ['install', ...options];
    if (!hasOption(options, '--destination')) {
      const codexDirectory = env.CODEX_HOME || path.join(os.homedir(), '.codex');
      result.push('--destination', path.join(codexDirectory, 'skills', 'full-project-context'));
    }
    return result;
  }
  throw new Error(`Unknown command: ${command}. Run full-project-context --help.`);
}

function findPython(env, platform = process.platform, execute = spawnSync) {
  const candidates = env.FULL_PROJECT_CONTEXT_PYTHON
    ? [[env.FULL_PROJECT_CONTEXT_PYTHON, []]]
    : platform === 'win32'
      ? [['py', ['-3']], ['python', []], ['python3', []]]
      : [['python3', []], ['python', []]];
  for (const [executable, prefix] of candidates) {
    const result = execute(executable, [...prefix, '-c', PROBE], {
      env, encoding: 'utf8', windowsHide: true, timeout: 5000, shell: false,
    });
    if (!result.error && result.status === 0) return { executable, prefix };
  }
  throw new Error('Python 3.10+ was not found. Install Python or set FULL_PROJECT_CONTEXT_PYTHON to its executable path.');
}

function run(argv = process.argv.slice(2)) {
  if (!argv.length || argv[0] === '--help' || argv[0] === '-h') {
    process.stdout.write(HELP);
    return 0;
  }
  if (argv[0] === '--version' || argv[0] === '-v') {
    process.stdout.write(`${version}\n`);
    return 0;
  }
  try {
    const env = { ...process.env, PYTHONUTF8: '1', PYTHONDONTWRITEBYTECODE: '1' };
    const args = buildArguments(argv, process.cwd(), env);
    const python = findPython(env);
    const result = spawnSync(python.executable, [...python.prefix, SCRIPT, ...args], {
      env, stdio: 'inherit', windowsHide: true, shell: false,
    });
    if (result.error) throw result.error;
    return result.status ?? 1;
  } catch (error) {
    process.stderr.write(`full-project-context: ${error.message}\n`);
    return 2;
  }
}

if (require.main === module) process.exitCode = run();

module.exports = { buildArguments, findPython, run };
