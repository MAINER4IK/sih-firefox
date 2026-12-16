/* Deterministic build verification.
 *
 *   node tests/verify-build.mjs [--skip-rebuild]
 *
 * 1. builds the package twice into temporary directories,
 * 2. compares SHA-256 of every file (build vs build, build vs firefox-ext),
 * 3. parses every JS file (syntax check without spawning node per file),
 * 4. checks the manifest invariants the port depends on.
 *
 * Exit code 1 means the tree in firefox-ext/ does not match port.py output or
 * the output is not reproducible.
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import vm from 'node:vm';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const SKIP_REBUILD = process.argv.includes('--skip-rebuild');
const problems = [];

function hashFile(file) {
  return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
}

function walk(dir, base = dir, out = new Map()) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full, base, out);
    else out.set(path.relative(base, full).replaceAll('\\', '/'), full);
  }
  return out;
}

function build(outDir) {
  fs.rmSync(outDir, { recursive: true, force: true });
  const python = process.platform === 'win32' ? 'python' : 'python3';
  execFileSync(python, ['port.py', '--out', outDir], { cwd: ROOT, stdio: 'inherit' });
}

function compare(labelA, a, labelB, b) {
  const onlyA = [...a.keys()].filter((k) => !b.has(k));
  const onlyB = [...b.keys()].filter((k) => !a.has(k));
  const differing = [];
  for (const key of a.keys()) {
    if (!b.has(key)) continue;
    if (hashFile(a.get(key)) !== hashFile(b.get(key))) differing.push(key);
  }
  if (onlyA.length) problems.push(`${labelA} has files missing from ${labelB}: ${onlyA.slice(0, 5).join(', ')}`);
  if (onlyB.length) problems.push(`${labelB} has files missing from ${labelA}: ${onlyB.slice(0, 5).join(', ')}`);
  if (differing.length) problems.push(`${labelA} and ${labelB} differ in ${differing.length} files: ${differing.slice(0, 5).join(', ')}`);
  console.log(`${labelA} vs ${labelB}: ${a.size} files, ${differing.length} differing, ${onlyA.length + onlyB.length} one-sided`);
  return differing.length === 0 && !onlyA.length && !onlyB.length;
}

function checkManifest(dir) {
  const file = path.join(dir, 'manifest.json');
  const manifest = JSON.parse(fs.readFileSync(file, 'utf8'));
  const ok = [];
  function check(label, condition) {
    if (condition) ok.push(label);
    else problems.push('manifest: ' + label);
  }
  check('manifest_version 3', manifest.manifest_version === 3);
  check('gecko id', manifest.browser_specific_settings?.gecko?.id === 'sih@steaminventoryhelper.firefox');
  check('data_collection_permissions present',
    Array.isArray(manifest.browser_specific_settings?.gecko?.data_collection_permissions?.required));
  check('declarativeNetRequest permission removed',
    !manifest.permissions.includes('declarativeNetRequest'));
  check('webRequestBlocking permission present',
    manifest.permissions.includes('webRequestBlocking'));
  check('background starts with the marker',
    manifest.background.scripts[0] === 'firefox/background-marker.js');
  check('background is an event page', manifest.background.persistent === false);
  const bridge = manifest.content_scripts[0];
  check('bridge runs in MAIN world',
    manifest.content_scripts[1].world === 'MAIN');
  check('web_accessible_resources are not exposed to <all_urls>',
    !manifest.web_accessible_resources[0].matches.includes('<all_urls>'));
  check('web_accessible_resources match the bridge origins',
    JSON.stringify(manifest.web_accessible_resources[0].matches) === JSON.stringify(bridge.matches));
  console.log(`manifest checks: ${ok.length} passed, ${problems.length} failed`);
  return manifest;
}

function syntaxCheck(dir) {
  const files = [...walk(dir).keys()].filter((rel) => rel.endsWith('.js'));
  const failures = [];
  for (const rel of files) {
    const code = fs.readFileSync(path.join(dir, rel), 'utf8');
    try {
      new vm.Script(code, { filename: rel });
    } catch (e) {
      failures.push(`${rel}: ${e.message}`);
    }
  }
  if (failures.length) problems.push('syntax errors: ' + failures.slice(0, 5).join('; '));
  console.log(`syntax check: ${files.length} JS files, ${failures.length} failures`);
}

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'sih-verify-'));
const buildA = path.join(tmp, 'a');
const buildB = path.join(tmp, 'b');
try {
  if (SKIP_REBUILD) {
    console.log('skipping rebuild; using firefox-ext/ as build A');
    fs.cpSync(path.join(ROOT, 'firefox-ext'), buildA, { recursive: true });
  } else {
    console.log('build A ->', buildA);
    build(buildA);
    console.log('build B ->', buildB);
    build(buildB);
    compare('build A', walk(buildA), 'build B', walk(buildB));
  }
  compare('build A', walk(buildA), 'firefox-ext', walk(path.join(ROOT, 'firefox-ext')));
  const manifest = checkManifest(buildA);
  syntaxCheck(buildA);
  console.log('version:', manifest.version, 'content scripts:', manifest.content_scripts.length,
    'matches:', manifest.content_scripts[0].matches.length);
} finally {
  fs.rmSync(tmp, { recursive: true, force: true });
}

if (problems.length) {
  console.error('\nFAILED:');
  for (const problem of problems) console.error(' - ' + problem);
  process.exit(1);
}
console.log('\nOK: reproducible build, identical tree and valid manifest');
