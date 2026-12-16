import test from 'node:test';
import assert from 'node:assert';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadScript } from './helpers.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const PRELUDE = path.join(here, '..', 'firefox-assets', 'prelude.js');
const ADDON_ID = 'sih@steaminventoryhelper.firefox';
const UUID = '11111111-2222-3333-4444-555555555555';
const BASE = 'moz-extension://' + UUID + '/';

function makeEnv(behavior = () => {}) {
  const calls = [];
  const chrome = {
    runtime: {
      id: ADDON_ID,
      lastError: undefined,
      getURL: (p) => BASE + String(p || '').replace(/^\/+/, ''),
      sendMessage(...args) {
        calls.push(args);
        const callback = args.find((a) => typeof a === 'function');
        behavior(args[0], callback, chrome);
      }
    }
  };
  const windowObj = {};
  const document = {
    documentElement: { getAttribute: (name) => (name === 'data-sih-fx-base' ? BASE : null) }
  };
  const sandbox = {
    chrome,
    window: windowObj,
    document,
    structuredClone,
    setTimeout,
    clearTimeout,
    Promise,
    console: { warn() {}, error() {}, log() {} }
  };
  sandbox.self = sandbox;
  loadScript(PRELUDE, sandbox);
  return { sandbox, chrome, calls, windowObj };
}

test('extension URL helpers build the moz-extension base and drop the id argument', () => {
  const env = makeEnv();
  assert.equal(env.sandbox.__SIH_FX_EXTBASE__(), BASE.replace(/\/$/, ''));
  assert.equal(env.sandbox.__SIH_FX_GETURL__('/assets/icon128.png'), BASE + 'assets/icon128.png');
  assert.equal(env.sandbox.__SIH_FX_URL__(ADDON_ID, '/assets/a'), BASE.replace(/\/$/, '') + '/assets/a');
  assert.equal(env.sandbox.__SIH_FX_URL__('/assets/a', 'b'), BASE.replace(/\/$/, '') + '/assets/ab');
  assert.equal(env.sandbox.__SIH_FX_URL__(UUID, '/x'), BASE.replace(/\/$/, '') + '/x');
});

test('asset reads are cached and concurrent reads share one round trip', async () => {
  const env = makeEnv((msg, cb) => {
    if (cb) cb({ ok: true, text: '<svg/>' });
  });
  const url = BASE + 'assets/icon.svg';
  const [a, b] = await Promise.all([
    env.sandbox.__SIH_FX_FETCH_ASSET__(url),
    env.sandbox.__SIH_FX_FETCH_ASSET__(url)
  ]);
  assert.equal(a, '<svg/>');
  assert.equal(b, '<svg/>');
  assert.equal(env.calls.length, 1);
  assert.equal(await env.sandbox.__SIH_FX_FETCH_ASSET__(url), '<svg/>');
  assert.equal(env.calls.length, 1);
});

test('asset read failures propagate the background error', async () => {
  const env = makeEnv((msg, cb) => {
    env.chrome.runtime.lastError = { message: 'not an extension asset' };
    if (cb) cb(undefined);
    env.chrome.runtime.lastError = undefined;
  });
  await assert.rejects(env.sandbox.__SIH_FX_FETCH_ASSET__(BASE + 'assets/x.svg'), /not an extension asset/);
});

test('asset reads time out instead of hanging the injected UI', async () => {
  const env = makeEnv(() => { /* never answers */ });
  env.windowObj.__SIH_FX_ASSET_TIMEOUT_MS__ = 20;
  await assert.rejects(env.sandbox.__SIH_FX_FETCH_ASSET__(BASE + 'assets/hang.svg'), /timed out/);
});

test('sendMessage drops a leading extension id and JSON-clones Proxy payloads', () => {
  const env = makeEnv();
  const proxy = new Proxy({ type: 'IMPORT', value: 1 }, {});
  env.chrome.runtime.sendMessage(ADDON_ID, proxy);
  const last = env.calls.at(-1);
  assert.equal(last.length, 1, 'the extension id must be removed');
  assert.deepEqual(last[0], { type: 'IMPORT', value: 1 });
});

test('CustomEvent details are cloned into the page compartment', () => {
  const pageWindow = {};
  class FakeCustomEvent {
    constructor(type, init) {
      this.type = type;
      this.detail = init && init.detail;
      this.bubbles = init && init.bubbles;
    }
  }
  const windowObj = { wrappedJSObject: pageWindow, CustomEvent: FakeCustomEvent };
  const chrome = {
    runtime: { id: ADDON_ID, getURL: (p) => BASE + String(p || '').replace(/^\/+/, ''), sendMessage() {} }
  };
  const sandbox = {
    chrome,
    window: windowObj,
    document: { documentElement: { getAttribute: () => BASE } },
    structuredClone,
    setTimeout,
    clearTimeout,
    cloneInto: (detail) => ({ cloned: true, detail }),
    console: { warn() {}, error() {}, log() {} }
  };
  sandbox.self = sandbox;
  loadScript(PRELUDE, sandbox);
  const event = new windowObj.CustomEvent('set-actual-code', { detail: { a: 1 }, bubbles: true });
  assert.deepEqual(event.detail, { cloned: true, detail: { a: 1 } });
  assert.equal(event.bubbles, true);
});
