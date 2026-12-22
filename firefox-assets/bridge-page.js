/* Steam Inventory Helper - Firefox port
 * MAIN world side of the page <-> extension bridge.
 *
 * Runs at document_start in the page itself (world: "MAIN", Firefox 128+).
 * Recreates the small part of chrome.runtime that Chrome exposes to pages
 * listed in externally_connectable.matches: sendMessage, connect, id,
 * getURL, getManifest, lastError. Everything is relayed through the isolated
 * bridge content script.
 *
 * Security model: the page compartment is untrusted. Configuration (extension
 * URL, UUID, manifest) is accepted only from the first legitimate bridge
 * message and is then pinned; later config frames are ignored, so a page script
 * cannot point getURL()/asset loading at another origin. All inbound frames are
 * checked for window, origin, channel, message kind and size.
 */
(function () {
  'use strict';

  var W = window;
  if (W.__SIH_FX_PAGE_BRIDGE__) return;
  W.__SIH_FX_PAGE_BRIDGE__ = true;

  var CHANNEL = '__SIH_FX_BRIDGE_V1__';
  var MAX_MESSAGE_BYTES = 8 * 1024 * 1024;
  var CONFIG_TIMEOUT_MS = 5000;
  var UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

  // Fallback only: content scripts read the real manifest from the API.
  var FALLBACK_MANIFEST = {
    manifest_version: 3,
    name: 'Steam Inventory Helper',
    short_name: 'SIH',
    version: '2.15.4'
  };

  function isPlainObject(value) {
    return !!value && typeof value === 'object' &&
      Object.prototype.toString.call(value) === '[object Object]';
  }

  function warnOnce(key, message) {
    W.__SIH_FX_PAGE_WARNED__ = W.__SIH_FX_PAGE_WARNED__ || Object.create(null);
    if (W.__SIH_FX_PAGE_WARNED__[key]) return;
    W.__SIH_FX_PAGE_WARNED__[key] = true;
    try { console.warn(message); } catch (e) {}
  }

  function sanitizeUuid(value) {
    return typeof value === 'string' && UUID_RE.test(value) ? value.toLowerCase() : '';
  }

  function normalizeBase(value, id) {
    var s = typeof value === 'string' ? value.trim() : '';
    if (/^moz-extension:\/\/[0-9a-f-]{36}\/$/i.test(s)) return s;
    return id ? 'moz-extension://' + id + '/' : '';
  }

  var docEl = document.documentElement;
  function attr(name) {
    try { return (docEl && docEl.getAttribute(name)) || ''; } catch (e) { return ''; }
  }

  var uuid = sanitizeUuid(attr('data-sih-fx-uuid'));
  var base = normalizeBase(attr('data-sih-fx-base'), uuid);
  var bootUuid = uuid;
  var manifest = FALLBACK_MANIFEST;

  var ready = false;
  var configured = false;
  var queue = [];
  var pending = Object.create(null);
  var ports = Object.create(null);
  var seq = 0;
  var configTimer = null;

  function post(obj) {
    obj.__sihBridge = CHANNEL;
    var origin = '*';
    try {
      if (W.location && W.location.origin && W.location.origin !== 'null') origin = W.location.origin;
    } catch (e) {}
    try {
      W.postMessage(obj, origin);
    } catch (e) {
      try { W.postMessage(obj, '*'); } catch (e2) {}
    }
  }

  function send(obj) {
    if (ready) post(obj);
    else queue.push(obj);
  }

  /* steam_hooks.script.js (page world) pins SIHID with writable:false after it
   * validates the id, so a plain assignment here throws "SIHID is read-only"
   * once per config/ready message and spams the page console. Same value, so
   * an existing pinned SIHID needs no write at all. */
  function setSihId(value) {
    try {
      if (W.SIHID === value) return;
    } catch (e) {}
    try {
      W.SIHID = value;
    } catch (e) {
      try {
        Object.defineProperty(W, 'SIHID', {
          value: value,
          writable: false,
          configurable: true,
          enumerable: true
        });
      } catch (e2) {}
    }
  }

  function applyConfig(nextUuid, nextBase, nextManifest) {
    var id = sanitizeUuid(nextUuid);
    var newBase = normalizeBase(nextBase, id);
    if (!id || !newBase) {
      warnOnce('bad-config', '[SIH/Firefox] ignoring an invalid bridge configuration');
      return false;
    }
    if (configured) {
      if (id !== uuid || newBase !== base) {
        warnOnce('config-pinned',
          '[SIH/Firefox] bridge configuration is already pinned; later changes are ignored');
      }
      return true;
    }
    if (bootUuid && id !== bootUuid) {
      warnOnce('config-mismatch',
        '[SIH/Firefox] ignoring a bridge configuration that does not match the content script');
      return false;
    }
    uuid = id;
    base = newBase;
    if (isPlainObject(nextManifest) && typeof nextManifest.version === 'string') {
      manifest = nextManifest;
    }
    configured = true;
    W.chrome.runtime.id = uuid;
    W.__SIH_FX_UUID__ = uuid;
    W.__SIH_FX_BASE__ = base;
    W.chrome.runtime.getManifest = function () { return manifest; };
    setSihId(uuid);
    return true;
  }

  function fire(cb, response) {
    if (typeof cb !== 'function') return;
    try { cb(response); } catch (e) { console.error('[SIH/Firefox] sendMessage callback failed', e); }
  }

  function settle(rid, ok, response, error) {
    var entry = pending[rid];
    if (!entry) return;
    delete pending[rid];
    var message = ok ? null : String(error || 'Could not establish connection. Receiving end does not exist.');
    if (entry.callback) {
      W.chrome.runtime.lastError = message ? { message: message } : undefined;
      try {
        fire(entry.callback, response);
      } finally {
        W.chrome.runtime.lastError = undefined;
      }
    }
    if (entry.resolve) {
      if (ok) entry.resolve(response);
      else entry.reject(new Error(message));
    }
  }

  function makeEvent() {
    var listeners = [];
    return {
      addListener: function (fn) {
        if (typeof fn === 'function' && listeners.indexOf(fn) < 0) listeners.push(fn);
      },
      removeListener: function (fn) {
        var i = listeners.indexOf(fn);
        if (i >= 0) listeners.splice(i, 1);
      },
      hasListener: function (fn) { return listeners.indexOf(fn) >= 0; },
      __fire: function (arg) {
        var copy = listeners.slice();
        for (var i = 0; i < copy.length; i++) {
          try { copy[i](arg); } catch (e) { console.error('[SIH/Firefox] port listener failed', e); }
        }
      }
    };
  }

  function looksLikeExtensionId(value) {
    if (typeof value !== 'string' || !value) return false;
    return value === uuid ||
      /^[a-p]{32}$/.test(value) ||
      UUID_RE.test(value) ||
      /^[^@\s]+@[^@\s]+$/.test(value);
  }

  function messageSize(value) {
    try { return JSON.stringify(value === undefined ? null : value).length; } catch (e) { return Infinity; }
  }

  /* Chrome's sendMessage signatures:
   *   sendMessage(message[, options][, callback])
   *   sendMessage(extensionId, message[, options][, callback])   (legacy)
   * The legacy id form is what the Chrome build of SIH uses in page scripts;
   * the bridge strips the id and keeps the message intact. */
  function parseSendArgs(args) {
    var callback = null;
    if (args.length && typeof args[args.length - 1] === 'function') callback = args.pop();
    if (args.length >= 2 && looksLikeExtensionId(args[0]) && typeof args[1] !== 'function') {
      args.shift();
    }
    var message = args[0];
    var options = null;
    if (args.length >= 2 && isPlainObject(args[1])) options = args[1];
    return { message: message, options: options, callback: callback };
  }

  function sendMessage() {
    var parsed = parseSendArgs(Array.prototype.slice.call(arguments));
    var callback = parsed.callback;
    var rid = ++seq;
    var entry = { callback: callback, resolve: null, reject: null };

    function fail(message) {
      if (!ready && queue.length) {
        for (var i = 0; i < queue.length; i++) {
          if (queue[i].k === 'sm' && queue[i].rid === rid) { queue.splice(i, 1); break; }
        }
      }
      settle(rid, false, undefined, message);
    }

    var promise = null;
    if (!callback) {
      promise = new Promise(function (resolve, reject) {
        entry.resolve = resolve;
        entry.reject = reject;
      });
    }
    pending[rid] = entry;
    if (parsed.message === undefined) {
      fail('No message was provided');
      return callback ? undefined : promise;
    }
    if (messageSize(parsed.message) > MAX_MESSAGE_BYTES) {
      fail('Message is too large for the page bridge');
      return callback ? undefined : promise;
    }
    send({ k: 'sm', rid: rid, msg: parsed.message });
    return callback ? undefined : promise;
  }

  function connect() {
    var args = Array.prototype.slice.call(arguments);
    var info = {};
    if (args.length > 1 && typeof args[0] === 'string' && isPlainObject(args[1])) info = args[1];
    else if (args.length === 1 && isPlainObject(args[0])) info = args[0];

    var pid = 'p' + (++seq) + '_' + Math.random().toString(36).slice(2, 8);
    var onMessage = makeEvent();
    var onDisconnect = makeEvent();

    var port = {
      name: (info && typeof info.name === 'string') ? info.name.slice(0, 256) : '',
      sender: { id: uuid, url: location.href, origin: location.origin },
      onMessage: onMessage,
      onDisconnect: onDisconnect,
      postMessage: function (message) {
        if (messageSize(message) > MAX_MESSAGE_BYTES) {
          warnOnce('port-msg-too-large', '[SIH/Firefox] port message dropped: too large');
          return;
        }
        send({ k: 'pm', pid: pid, msg: message });
      },
      disconnect: function () {
        send({ k: 'pd', pid: pid });
        delete ports[pid];
      }
    };

    ports[pid] = port;
    send({ k: 'cn', pid: pid, name: port.name });
    return port;
  }

  var runtime = {
    id: uuid,
    lastError: undefined,
    getURL: function (path) {
      return base + String(path == null ? '' : path).replace(/^\/+/, '');
    },
    getManifest: function () { return manifest; },
    sendMessage: sendMessage,
    connect: connect,
    onMessage: makeEvent(),
    onMessageExternal: makeEvent(),
    onConnect: makeEvent(),
    onConnectExternal: makeEvent(),
    setUninstallURL: function () {},
    reload: function () {}
  };

  var chromeObject = (W.chrome && typeof W.chrome === 'object') ? W.chrome : {};
  chromeObject.runtime = runtime;
  W.chrome = chromeObject;

  W.__SIH_FX_UUID__ = uuid;
  W.__SIH_FX_BASE__ = base;
  if (uuid) setSihId(uuid);

  function flushQueue() {
    ready = true;
    if (configTimer) { clearTimeout(configTimer); configTimer = null; }
    var queued = queue;
    queue = [];
    for (var i = 0; i < queued.length; i++) post(queued[i]);
  }

  configTimer = setTimeout(function () {
    configTimer = null;
    if (ready) return;
    warnOnce('bridge-timeout', '[SIH/Firefox] the page bridge did not receive its configuration in time');
    var queued = queue;
    queue = [];
    for (var i = 0; i < queued.length; i++) {
      var item = queued[i];
      if (item.k === 'sm') settle(item.rid, false, undefined, 'The page bridge is not available');
      else if (item.k === 'cn') {
        var port = ports[item.pid];
        if (port) {
          delete ports[item.pid];
          runtime.lastError = { message: 'The page bridge is not available' };
          try { port.onDisconnect.__fire(port); } finally { runtime.lastError = undefined; }
        }
      }
    }
    ready = true;
  }, CONFIG_TIMEOUT_MS);

  W.addEventListener('message', function (event) {
    if (event.source && event.source !== W) return;
    if (event.origin !== W.location.origin &&
        !(event.origin === 'null' && W.location.origin === 'null')) {
      return;
    }
    var data = event.data;
    if (!isPlainObject(data) || data.__sihBridge !== CHANNEL) return;

    switch (data.k) {
      case 'ready':
      case 'cfg': {
        if (typeof data.uuid !== 'string' || !data.uuid) break;
        var ok = applyConfig(data.uuid, data.base, data.manifest);
        if (ok) flushQueue();
        break;
      }
      case 'smr':
        if (typeof data.rid !== 'number' && typeof data.rid !== 'string') return;
        settle(data.rid, data.ok === true, data.res, data.err);
        break;
      case 'pm': {
        if (typeof data.pid !== 'string') return;
        var port = ports[data.pid];
        if (port) port.onMessage.__fire(data.msg);
        break;
      }
      case 'pd': {
        if (typeof data.pid !== 'string') return;
        var closed = ports[data.pid];
        if (closed) {
          delete ports[data.pid];
          runtime.lastError = data.err ? { message: String(data.err) } : undefined;
          try { closed.onDisconnect.__fire(closed); } finally { runtime.lastError = undefined; }
        }
        break;
      }
      default:
        break;
    }
  }, false);

  post({ k: 'cfg', request: true });
})();
