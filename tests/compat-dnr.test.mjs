import test from 'node:test';
import assert from 'node:assert';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  createChrome, createStorage, flush, loadScript, requestDetails
} from './helpers.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const compat = path.join(here, '..', 'firefox-assets', 'compat.js');
const ADDON_ID = 'sih@steaminventoryhelper.firefox';
const UUID = '11111111-2222-3333-4444-555555555555';
const BASE = 'moz-extension://' + UUID + '/';

function runCompat(chrome, extra = {}) {
  const sandbox = {
    chrome,
    console: { log() {}, info() {}, warn() {}, error() {}, debug() {} },
    URL,
    setTimeout,
    clearTimeout,
    fetch: async () => ({ ok: false, status: 404, text: async () => '' }),
    __SIH_FX_BACKGROUND__: true,
    ...extra
  };
  sandbox.self = sandbox;
  loadScript(compat, sandbox);
  return sandbox;
}

function dnr(chrome) {
  return chrome.declarativeNetRequest;
}

function sendHeaders(chrome, details) {
  const listener = chrome.webRequest.onBeforeSendHeaders.listeners[0].fn;
  return listener(details);
}

function beforeRequest(chrome, details) {
  const listener = chrome.webRequest.onBeforeRequest.listeners[0].fn;
  return listener(details);
}

function cookieRule(overrides = {}) {
  return {
    id: 11,
    priority: 5,
    action: {
      type: 'modifyHeaders',
      requestHeaders: [{ header: 'Cookie', operation: 'set', value: 'steamLoginSecure=test' }]
    },
    condition: {
      requestDomains: ['steamcommunity.com'],
      initiatorDomains: [ADDON_ID],
      resourceTypes: ['xmlhttprequest']
    },
    ...overrides
  };
}

test('polyfill replaces the native API when the permission is present', async () => {
  const native = { getDynamicRules() { throw new Error('native should not be used'); } };
  const chrome = createChrome({ nativeDnr: native });
  runCompat(chrome);
  assert.equal(dnr(chrome).__sihFx.kind, 'polyfill');
  assert.equal(dnr(chrome).__sihFx.diagnostics().shadowedNative, true);
  assert.equal(chrome.webRequest.onBeforeRequest.count(), 1);
  assert.equal(chrome.webRequest.onBeforeSendHeaders.count(), 1);
  assert.notEqual(dnr(chrome), native);
});

test('polyfill still registers listeners when the native namespace cannot be replaced', async () => {
  const native = { getDynamicRules() {} };
  const chrome = createChrome({ nativeDnr: native, readOnlyNativeDnr: true });
  const sandbox = runCompat(chrome);
  assert.equal(chrome.webRequest.onBeforeSendHeaders.count(), 1);
  assert.equal(chrome.declarativeNetRequest, native);
  const diagnostics = sandbox.__SIH_FX_DNR_DIAGNOSTICS__();
  assert.equal(diagnostics.shadowedNative, false);
  assert.match(String(diagnostics.lastError), /cannot replace/i);
});

test('dynamic and session rules are restored from their storage areas', async () => {
  const dynamic = cookieRule();
  const session = {
    id: 21,
    priority: 1,
    action: { type: 'modifyHeaders', requestHeaders: [{ header: 'Origin', operation: 'set', value: 'https://steamcommunity.com' }] },
    condition: { urlFilter: '|https://steamcommunity.com/market/orderbook?' }
  };
  const local = createStorage({ __sihFxDnrDynamicV2: [dynamic] });
  const sessionStore = createStorage({ __sihFxDnrSessionV2: [session] });
  const chrome = createChrome({ local, session: sessionStore });
  runCompat(chrome);
  await flush();
  const info = dnr(chrome).__sihFx.diagnostics();
  assert.deepEqual(info.counts, { dynamic: 1, session: 1 });

  const result = sendHeaders(chrome, requestDetails({
    url: 'https://steamcommunity.com/market/orderbook?appid=730',
    type: 'xmlhttprequest',
    requestHeaders: []
  }));
  assert.ok(result);
  assert.equal(result.requestHeaders.find((h) => h.name === 'Origin').value, 'https://steamcommunity.com');
  assert.equal(result.requestHeaders.find((h) => h.name === 'Cookie').value, 'steamLoginSecure=test');
});

test('requests that arrive before the rule store is loaded are reported, not silently patched', async () => {
  const local = createStorage({ __sihFxDnrDynamicV2: [cookieRule()] });
  const session = createStorage();
  local.__defer();
  session.__defer();
  const chrome = createChrome({ local, session });
  runCompat(chrome);
  const early = sendHeaders(chrome, requestDetails({ requestHeaders: [] }));
  assert.equal(early, undefined);
  assert.equal(dnr(chrome).__sihFx.diagnostics().deferredRequests, 1);

  local.__release();
  session.__release();
  await flush();
  const late = sendHeaders(chrome, requestDetails({ requestHeaders: [] }));
  assert.ok(late);
  assert.equal(late.requestHeaders[0].name, 'Cookie');
});

test('rules are persisted to storage and session rules stay out of storage.local', async () => {
  const local = createStorage();
  const session = createStorage();
  const chrome = createChrome({ local, session });
  runCompat(chrome);
  await flush();
  await dnr(chrome).updateDynamicRules({ addRules: [cookieRule()] });
  await dnr(chrome).updateSessionRules({ addRules: [{ ...cookieRule(), id: 31 }] });
  assert.equal(local.__data.__sihFxDnrDynamicV2.length, 1);
  assert.equal(session.__data.__sihFxDnrSessionV2.length, 1);
  assert.ok(!Object.prototype.hasOwnProperty.call(local.__data, '__sihFxDnrSessionV2'));
});

test('storage write failures reach the callback through runtime.lastError', async () => {
  const local = createStorage();
  const chrome = createChrome({ local });
  local.set = (items, cb) => {
    chrome.runtime.lastError = { message: 'disk full' };
    try { cb(); } finally { chrome.runtime.lastError = undefined; }
  };
  runCompat(chrome);
  await flush();
  let seen = 'not-called';
  let cleared = null;
  let called = false;
  chrome.declarativeNetRequest.updateDynamicRules({ addRules: [cookieRule()] }, () => {
    called = true;
    seen = chrome.runtime.lastError && chrome.runtime.lastError.message;
    queueMicrotask(() => { cleared = chrome.runtime.lastError; });
  });
  await flush(10);
  assert.equal(called, true);
  assert.equal(seen, 'disk full');
  await flush();
  assert.equal(cleared, undefined);
});

test('priority and allow rules are evaluated in Chrome precedence order', async () => {
  const chrome = createChrome();
  runCompat(chrome);
  await flush();
  const api = dnr(chrome);
  await api.updateDynamicRules({
    addRules: [
      { id: 41, priority: 5, action: { type: 'modifyHeaders', requestHeaders: [{ header: 'Referer', operation: 'set', value: 'high' }] }, condition: { urlFilter: 'prio' } },
      { id: 42, priority: 1, action: { type: 'allow' }, condition: { urlFilter: 'prio' } },
      { id: 43, priority: 1, action: { type: 'modifyHeaders', requestHeaders: [{ header: 'Cookie', operation: 'set', value: 'low' }] }, condition: { urlFilter: 'prio' } }
    ]
  });
  const result = sendHeaders(chrome, requestDetails({ url: 'https://example.com/prio', requestHeaders: [] }));
  assert.ok(result);
  assert.equal(result.requestHeaders.length, 1);
  assert.equal(result.requestHeaders[0].header, undefined);
  assert.equal(result.requestHeaders[0].name, 'Referer');
  assert.equal(result.requestHeaders[0].value, 'high');

  await api.updateDynamicRules({
    addRules: [
      { id: 44, priority: 6, action: { type: 'allow' }, condition: { urlFilter: 'prio2' } },
      { id: 45, priority: 2, action: { type: 'modifyHeaders', requestHeaders: [{ header: 'Cookie', operation: 'set', value: 'low' }] }, condition: { urlFilter: 'prio2' } }
    ]
  });
  assert.equal(sendHeaders(chrome, requestDetails({ url: 'https://example.com/prio2', requestHeaders: [] })), undefined);
});

test('block, redirect and upgradeScheme are handled on onBeforeRequest', async () => {
  const chrome = createChrome();
  runCompat(chrome);
  await flush();
  await dnr(chrome).updateDynamicRules({
    addRules: [
      { id: 51, priority: 9, action: { type: 'block' }, condition: { urlFilter: 'block-me' } },
      { id: 52, priority: 9, action: { type: 'redirect', redirect: { url: 'https://example.com/landing' } }, condition: { urlFilter: 'redirect-me' } },
      { id: 53, priority: 9, action: { type: 'upgradeScheme' }, condition: { urlFilter: 'upgrade-me' } }
    ]
  });
  assert.deepEqual(beforeRequest(chrome, requestDetails({ url: 'https://example.com/block-me' })), { cancel: true });
  assert.deepEqual(beforeRequest(chrome, requestDetails({ url: 'https://example.com/redirect-me' })), { redirectUrl: 'https://example.com/landing' });
  assert.deepEqual(beforeRequest(chrome, requestDetails({ url: 'http://example.com/upgrade-me' })), { redirectUrl: 'https://example.com/upgrade-me' });
});

test('resourceTypes, requestMethods, requestDomains and tabIds filter rules', async () => {
  const chrome = createChrome();
  runCompat(chrome);
  await flush();
  await dnr(chrome).updateDynamicRules({
    addRules: [{
      id: 61,
      priority: 7,
      action: { type: 'modifyHeaders', requestHeaders: [{ header: 'Cookie', operation: 'set', value: 'x' }] },
      condition: {
        requestDomains: ['steamcommunity.com'],
        initiatorDomains: [ADDON_ID],
        resourceTypes: ['main_frame'],
        requestMethods: ['POST'],
        tabIds: [7]
      }
    }]
  });
  const good = { url: 'https://steamcommunity.com/x', type: 'main_frame', method: 'POST', tabId: 7, requestHeaders: [] };
  assert.ok(sendHeaders(chrome, requestDetails(good)));
  assert.equal(sendHeaders(chrome, requestDetails({ ...good, type: 'image' })), undefined);
  assert.equal(sendHeaders(chrome, requestDetails({ ...good, method: 'GET' })), undefined);
  assert.equal(sendHeaders(chrome, requestDetails({ ...good, tabId: 8 })), undefined);
  assert.equal(sendHeaders(chrome, requestDetails({ ...good, url: 'https://example.com/x' })), undefined);
  assert.equal(sendHeaders(chrome, requestDetails({ ...good, initiator: 'https://example.com/' })), undefined);
});

test('unsupported conditions and actions are skipped and recorded', async () => {
  const chrome = createChrome();
  runCompat(chrome);
  await flush();
  await dnr(chrome).updateDynamicRules({
    addRules: [
      { id: 71, priority: 5, action: { type: 'modifyHeaders', requestHeaders: [{ header: 'Cookie', operation: 'set', value: 'x' }] }, condition: { urlFilter: 'unsupported-condition', domainType: 'thirdParty' } },
      { id: 72, priority: 5, action: { type: 'allowAllRequests' }, condition: { urlFilter: 'allow-all' } }
    ]
  });
  assert.equal(sendHeaders(chrome, requestDetails({ url: 'https://example.com/unsupported-condition', requestHeaders: [] })), undefined);
  assert.equal(beforeRequest(chrome, requestDetails({ url: 'https://example.com/allow-all' })), undefined);
  const info = dnr(chrome).__sihFx.diagnostics();
  const kinds = info.unsupported.map((u) => u.kind + ':' + u.detail);
  assert.ok(kinds.some((k) => k.includes('domainType')), JSON.stringify(kinds));
  assert.ok(kinds.some((k) => k.includes('allowAllRequests')), JSON.stringify(kinds));
});

test('core.sih.app gets the Chrome origin even with no rules at all', async () => {
  const chrome = createChrome();
  runCompat(chrome);
  await flush();
  const result = sendHeaders(chrome, requestDetails({
    url: 'https://core.sih.app/sih/user',
    requestHeaders: [{ name: 'Origin', value: 'moz-extension://' + UUID }]
  }));
  assert.ok(result);
  assert.equal(result.requestHeaders[0].value, 'chrome-extension://cmeakgjggjdlcpncigglobpjbkabhmjl');
});

test('no polyfill in extension pages (background marker absent)', async () => {
  const chrome = createChrome();
  const sandbox = {
    chrome,
    console: { log() {}, info() {}, warn() {}, error() {}, debug() {} },
    URL,
    setTimeout,
    clearTimeout
  };
  sandbox.self = sandbox;
  loadScript(compat, sandbox);
  assert.equal(chrome.declarativeNetRequest, undefined);
  assert.equal(chrome.webRequest.onBeforeSendHeaders.count(), 0);
});
