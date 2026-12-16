/* Minimal dependency-free test helpers: a fake WebExtension environment and a
 * vm-based script loader. No jsdom, no npm packages. */

import fs from 'node:fs';
import vm from 'node:vm';

export function makeEvent(kind = 'event') {
  const listeners = [];
  return {
    kind,
    listeners,
    addListener(fn, filter, extra) {
      listeners.push({ fn, filter, extra });
    },
    removeListener(fn) {
      const i = listeners.findIndex((entry) => entry.fn === fn);
      if (i >= 0) listeners.splice(i, 1);
    },
    hasListener(fn) {
      return listeners.some((entry) => entry.fn === fn);
    },
    fire(...args) {
      return listeners.map((entry) => entry.fn(...args));
    },
    count() {
      return listeners.length;
    }
  };
}

export function createStorage(initial = {}, options = {}) {
  const data = { ...initial };
  const writes = [];
  const reads = [];
  let defer = false;
  const queue = [];
  const api = {
    get(keys, callback) {
      reads.push(keys);
      const run = () => {
        const out = {};
        const list = Array.isArray(keys) ? keys : [keys];
        for (const key of list) if (key in data) out[key] = clone(data[key]);
        callback(out);
      };
      if (defer) queue.push(run);
      else run();
    },
    set(items, callback) {
      writes.push(clone(items));
      const run = () => {
        for (const [key, value] of Object.entries(items)) data[key] = clone(value);
        if (callback) callback();
      };
      run();
    },
    __data: data,
    __writes: writes,
    __reads: reads,
    __defer() { defer = true; },
    __release() {
      defer = false;
      const queued = queue.splice(0);
      for (const run of queued) run();
    },
    __pending() { return queue.length; }
  };
  return api;
}

function clone(value) {
  return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
}

export function createChrome(options = {}) {
  const runtime = {
    id: options.addonId || 'sih@steaminventoryhelper.firefox',
    lastError: undefined,
    getURL: (path) => (options.base || 'moz-extension://11111111-2222-3333-4444-555555555555/') + String(path || '').replace(/^\/+/, ''),
    getManifest: () => options.manifest || { manifest_version: 3, version: '2.15.0' },
    onMessage: makeEvent('runtime.onMessage'),
    onConnect: makeEvent('runtime.onConnect')
  };

  const chrome = {
    runtime,
    storage: {
      local: options.local || createStorage(),
      session: options.session || createStorage()
    },
    webRequest: {
      onBeforeRequest: makeEvent('webRequest.onBeforeRequest'),
      onBeforeSendHeaders: makeEvent('webRequest.onBeforeSendHeaders')
    },
    notifications: {
      create: options.notificationsCreate || ((id, opts, cb) => { if (cb) cb(id); })
    },
    management: {
      getAll: (cb) => { if (cb) cb([]); }
    },
    windows: {}
  };

  if (options.nativeDnr) {
    Object.defineProperty(chrome, 'declarativeNetRequest', options.readOnlyNativeDnr
      ? { value: options.nativeDnr, writable: false, configurable: false, enumerable: true }
      : { value: options.nativeDnr, writable: true, configurable: true, enumerable: true });
  }
  if (!options.noSession) chrome.storage.session = options.session || createStorage();
  else delete chrome.storage.session;

  return chrome;
}

export function makeDocument(attributes = {}) {
  const attrs = { ...attributes };
  return {
    documentElement: {
      getAttribute(name) { return name in attrs ? attrs[name] : null; },
      setAttribute(name, value) { attrs[name] = String(value); },
      removeAttribute(name) { delete attrs[name]; }
    },
    __attrs: attrs
  };
}

export function loadScript(file, sandbox) {
  const code = fs.readFileSync(file, 'utf8');
  const context = vm.createContext(sandbox);
  vm.runInContext(code, context, { filename: file });
  return context;
}

export function flush(times = 6) {
  let chain = Promise.resolve();
  for (let i = 0; i < times; i++) chain = chain.then(() => undefined);
  return chain;
}

export function requestDetails(overrides = {}) {
  return {
    url: 'https://steamcommunity.com/profiles/76561198000000000/inventory',
    method: 'GET',
    type: 'xmlhttprequest',
    tabId: 7,
    requestId: '1',
    initiator: 'moz-extension://11111111-2222-3333-4444-555555555555/',
    requestHeaders: [],
    ...overrides
  };
}
