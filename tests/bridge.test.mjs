import test from 'node:test';
import assert from 'node:assert';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { flush, loadScript, makeEvent } from './helpers.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const PAGE = path.join(here, '..', 'firefox-assets', 'bridge-page.js');
const ISOLATED = path.join(here, '..', 'firefox-assets', 'bridge-isolated.js');
const ADDON_ID = 'sih@steaminventoryhelper.firefox';
const UUID = '11111111-2222-3333-4444-555555555555';
const BASE = 'moz-extension://' + UUID + '/';
const ORIGIN = 'https://steamcommunity.com';
const CHANNEL = '__SIH_FX_BRIDGE_V1__';

function makeBus() {
  const registries = [];
  function makeWindow() {
    const events = new Map();
    const win = {
      location: { href: ORIGIN + '/x', origin: ORIGIN },
      postMessage(data) {
        queueMicrotask(() => {
          for (const registry of registries) {
            for (const fn of registry.events.get('message') || []) {
              fn({ data, origin: registry.window.location.origin, source: registry.window });
            }
          }
        });
      },
      addEventListener(type, fn) {
        const list = events.get(type) || [];
        list.push(fn);
        events.set(type, list);
      },
      removeEventListener(type, fn) {
        const list = events.get(type) || [];
        const i = list.indexOf(fn);
        if (i >= 0) list.splice(i, 1);
      },
      dispatch(type, event) {
        for (const fn of events.get(type) || []) fn(event);
      }
    };
    win.__events = events;
    registries.push({ window: win, events });
    return win;
  }
  return { makeWindow };
}

function makeBackground(handler) {
  const sent = [];
  const portCreated = [];
  const runtime = {
    id: ADDON_ID,
    lastError: undefined,
    getURL: (p) => BASE + String(p || '').replace(/^\/+/, ''),
    getManifest: () => ({ manifest_version: 3, name: 'Steam Inventory Helper', short_name: 'SIH', version: '2.15.0' })
  };
  runtime.sendMessage = (message, callback) => {
    sent.push(message);
    const response = handler(message, runtime);
    if (typeof callback === 'function') callback(response);
  };
  runtime.connect = (info) => {
    const port = {
      name: info && info.name,
      onMessage: makeEvent('port.onMessage'),
      onDisconnect: makeEvent('port.onDisconnect'),
      messages: [],
      postMessage(message) { port.messages.push({ __sihPort: true, payload: message }); },
      disconnect() { port.disconnected = true; port.onDisconnect.fire(port); }
    };
    portCreated.push(port);
    return port;
  };
  return { runtime, sent, portCreated };
}

function setup(handler) {
  const bus = makeBus();
  const pageWin = bus.makeWindow();
  const isolatedWin = bus.makeWindow();
  const background = makeBackground(handler);
  const chrome = { runtime: background.runtime };

  const pageSandbox = {
    window: pageWin,
    location: pageWin.location,
    document: { documentElement: { getAttribute: () => null, setAttribute() {} } },
    console: { warn() {}, error() {}, log() {} },
    setTimeout,
    clearTimeout,
    Promise
  };
  const isolatedSandbox = {
    window: isolatedWin,
    location: isolatedWin.location,
    document: { documentElement: { getAttribute: () => null, setAttribute() {} } },
    console: { warn() {}, error() {}, log() {} },
    chrome,
    setTimeout,
    clearTimeout,
    Promise,
    URL
  };

  loadScript(PAGE, pageSandbox);
  loadScript(ISOLATED, isolatedSandbox);
  return { pageWin, isolatedWin, background, chrome };
}

async function ready(env) {
  await flush(8);
  assert.ok(env.pageWin.chrome, 'page bridge must install window.chrome');
}

test('sendMessage round trip works with the legacy id form and lastError is clean', async () => {
  const env = setup((msg) => ({ ok: true, payload: msg.payload }));
  await ready(env);
  let received = null;
  let lastError = 'not-called';
  env.pageWin.chrome.runtime.sendMessage(ADDON_ID, { type: 'PING' }, (response) => {
    received = response;
    lastError = env.pageWin.chrome.runtime.lastError;
  });
  await flush();
  assert.deepEqual(received, { ok: true, payload: { type: 'PING' } });
  assert.equal(lastError, undefined);
});

test('errors are visible through chrome.runtime.lastError inside the callback only', async () => {
  const env = setup((msg, runtime) => {
    runtime.lastError = { message: 'background exploded' };
    queueMicrotask(() => { runtime.lastError = undefined; });
    return undefined;
  });
  await ready(env);
  let seen = null;
  let after = 'not-checked';
  env.pageWin.chrome.runtime.sendMessage({ type: 'PING' }, () => {
    seen = env.pageWin.chrome.runtime.lastError && env.pageWin.chrome.runtime.lastError.message;
    queueMicrotask(() => { after = env.pageWin.chrome.runtime.lastError; });
  });
  await flush();
  assert.equal(seen, 'background exploded');
  assert.equal(after, undefined);
});

test('promise form resolves and rejects', async () => {
  let fail = false;
  const env = setup((msg, runtime) => {
    if (fail) {
      runtime.lastError = { message: 'no receiver' };
      return undefined;
    }
    return { ok: true };
  });
  await ready(env);
  assert.deepEqual(await env.pageWin.chrome.runtime.sendMessage({ type: 'PING' }), { ok: true });
  fail = true;
  await assert.rejects(env.pageWin.chrome.runtime.sendMessage({ type: 'PING' }), /no receiver/);
});

test('sendMessage keeps the message when an options object is passed', async () => {
  const env = setup((msg) => msg.payload);
  await ready(env);
  let received = null;
  env.pageWin.chrome.runtime.sendMessage({ type: 'WITH_OPTIONS' }, { includeTlsChannelId: true }, (response) => {
    received = response;
  });
  await flush();
  assert.deepEqual(received, { type: 'WITH_OPTIONS' });
});

test('a forged configuration frame cannot repoint the extension URL', async () => {
  const env = setup(() => undefined);
  await ready(env);
  const before = env.pageWin.chrome.runtime.getURL('assets/icon128.png');
  const listeners = env.pageWin.__events.get('message');
  for (const fn of listeners) {
    fn({
      source: env.pageWin,
      origin: ORIGIN,
      data: { __sihBridge: CHANNEL, k: 'ready', uuid: 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee', base: 'moz-extension://aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee/' }
    });
  }
  await flush();
  assert.equal(env.pageWin.chrome.runtime.getURL('assets/icon128.png'), before);
  assert.equal(env.pageWin.chrome.runtime.id, UUID);
});

test('frames from another origin are ignored', async () => {
  const bus = makeBus();
  const pageWin = bus.makeWindow();
  const sandbox = {
    window: pageWin,
    location: pageWin.location,
    document: { documentElement: { getAttribute: () => null, setAttribute() {} } },
    console: { warn() {}, error() {}, log() {} },
    setTimeout,
    clearTimeout,
    Promise
  };
  loadScript(PAGE, sandbox);
  for (const fn of pageWin.__events.get('message')) {
    fn({
      source: pageWin,
      origin: 'https://evil.example',
      data: { __sihBridge: CHANNEL, k: 'ready', uuid: UUID, base: BASE }
    });
  }
  assert.equal(pageWin.chrome.runtime.id, '');
  assert.equal(pageWin.chrome.runtime.getURL('assets/x.png'), 'assets/x.png');
  // Let the real (valid) configuration through so the config timer is cleared.
  for (const fn of pageWin.__events.get('message')) {
    fn({ source: pageWin, origin: ORIGIN, data: { __sihBridge: CHANNEL, k: 'ready', uuid: UUID, base: BASE } });
  }
  await flush();
});

test('unknown verbs from the page are not forwarded to the background', async () => {
  const env = setup((msg) => msg);
  await ready(env);
  env.background.sent.length = 0;
  for (const fn of env.pageWin.__events.get('message')) {
    fn({ source: env.pageWin, origin: ORIGIN, data: { __sihBridge: CHANNEL, k: 'evil', msg: { type: 'X' } } });
  }
  await flush();
  assert.equal(env.background.sent.length, 0);
});

test('oversized messages are rejected before they reach the background', async () => {
  const env = setup((msg) => msg);
  await ready(env);
  const huge = 'x'.repeat(8 * 1024 * 1024 + 1);
  let error = null;
  env.pageWin.chrome.runtime.sendMessage({ type: 'HUGE', data: huge }, () => {
    error = env.pageWin.chrome.runtime.lastError && env.pageWin.chrome.runtime.lastError.message;
  });
  await flush();
  assert.match(String(error), /too large/i);
});

test('ports are created, relayed both ways and closed', async () => {
  const env = setup(() => undefined);
  await ready(env);
  const port = env.pageWin.chrome.runtime.connect({ name: 'sih-test' });
  await flush();
  assert.equal(env.background.portCreated.length, 1);
  const backgroundPort = env.background.portCreated[0];
  assert.match(backgroundPort.name, /^__SIH_FX_EXT_PORT__/);

  let got = null;
  port.onMessage.addListener((msg) => { got = msg; });
  backgroundPort.onMessage.fire({ __sihPort: true, payload: { hello: 1 } });
  await flush();
  assert.deepEqual(got, { hello: 1 });

  port.postMessage({ question: 2 });
  await flush();
  assert.deepEqual(backgroundPort.messages.at(-1), { __sihPort: true, payload: { question: 2 } });

  let disconnectError = 'not-called';
  port.onDisconnect.addListener(() => {
    disconnectError = env.pageWin.chrome.runtime.lastError && env.pageWin.chrome.runtime.lastError.message;
  });
  backgroundPort.onDisconnect.fire(backgroundPort);
  await flush();
  assert.equal(disconnectError, undefined);
});
