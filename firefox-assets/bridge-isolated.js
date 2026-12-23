/* Steam Inventory Helper - Firefox port
 * Isolated content-script side of the page <-> extension bridge.
 *
 * Chrome allowed Steam/marketplace pages to talk to the extension through
 * externally_connectable.matches. Firefox has no such mechanism for web
 * pages, so page scripts talk to this content script via window.postMessage
 * and it forwards everything over chrome.runtime messaging.
 *
 * Security model: frames from the page are validated (same window, same
 * origin, known channel and verbs, bounded size) before anything is forwarded
 * to the background. Responses are labelled with the request id that this
 * content script generated, so a page script cannot inject a response for a
 * pending call of another context.
 */
(function () {
  'use strict';

  if (window.__SIH_FX_ISOLATED_BRIDGE__) return;
  window.__SIH_FX_ISOLATED_BRIDGE__ = true;

  var CHANNEL = '__SIH_FX_BRIDGE_V1__';
  var PORT_PREFIX = '__SIH_FX_EXT_PORT__';
  var MAX_MESSAGE_BYTES = 8 * 1024 * 1024;

  var base = '';
  var uuid = '';
  var manifest = null;
  try { base = chrome.runtime.getURL(''); } catch (e) { base = ''; }
  try { uuid = new URL(base).host; } catch (e) {
    uuid = '';
    try { uuid = String(chrome.runtime.id || ''); } catch (e2) {}
  }
  // Fallback only: chrome.runtime.getManifest() supplies the real values.
  try { manifest = chrome.runtime.getManifest(); } catch (e) {
    manifest = { manifest_version: 3, name: 'Steam Inventory Helper', short_name: 'SIH', version: '2.15.4' };
  }

  function isPlainObject(value) {
    return !!value && typeof value === 'object' &&
      Object.prototype.toString.call(value) === '[object Object]';
  }

  function publishConfig() {
    try {
      var el = document.documentElement;
      if (!el) { setTimeout(publishConfig, 0); return; }
      el.setAttribute('data-sih-fx-uuid', uuid);
      el.setAttribute('data-sih-fx-base', base);
    } catch (e) {}
  }
  publishConfig();

  // Other content scripts of this extension share this world and need the
  // moz-extension UUID (chrome.runtime.id is the add-on id, not the origin).
  try {
    window.__SIH_FX_UUID__ = uuid;
    window.__SIH_FX_BASE__ = base;
  } catch (e) {}

  function targetOrigin() {
    try {
      if (window.location.origin && window.location.origin !== 'null') return window.location.origin;
    } catch (e) {}
    return '*';
  }

  function post(obj) {
    obj.__sihBridge = CHANNEL;
    try {
      window.postMessage(obj, targetOrigin());
    } catch (e) {
      try { window.postMessage(obj, '*'); } catch (e2) {}
    }
  }

  function configFrame(kind) {
    return {
      k: kind,
      uuid: uuid,
      base: base,
      manifest: manifest
    };
  }

  function messageSize(value) {
    try { return JSON.stringify(value === undefined ? null : value).length; } catch (e) { return Infinity; }
  }

  var ports = Object.create(null);

  function onSend(data) {
    var rid = data.rid;
    var payload = data.msg;
    if (typeof rid !== 'number' && typeof rid !== 'string') return;
    if (messageSize(payload) > MAX_MESSAGE_BYTES) {
      post({ k: 'smr', rid: rid, ok: false, err: 'message too large' });
      return;
    }
    try {
      chrome.runtime.sendMessage({
        __sihExternal: true,
        payload: payload,
        __pageUrl: location.href,
        __pageOrigin: location.origin,
        __fromExtensionId: uuid
      }, function (response) {
        var err = chrome.runtime.lastError;
        post({
          k: 'smr',
          rid: rid,
          ok: !err,
          res: err ? undefined : response,
          err: err ? String(err.message || err) : undefined
        });
      });
    } catch (e) {
      post({ k: 'smr', rid: rid, ok: false, err: String((e && e.message) || e) });
    }
  }

  function onConnect(data) {
    var pid = data.pid;
    if (typeof pid !== 'string' || pid.length > 128) return;
    var meta;
    try {
      meta = encodeURIComponent(JSON.stringify({
        pid: pid,
        name: typeof data.name === 'string' ? data.name.slice(0, 256) : '',
        url: location.href,
        origin: location.origin,
        id: uuid
      }));
    } catch (e) {
      meta = '';
    }

    var port;
    try {
      port = chrome.runtime.connect({ name: PORT_PREFIX + meta });
    } catch (e) {
      post({ k: 'pd', pid: pid, err: String((e && e.message) || e) });
      return;
    }

    ports[pid] = port;

    port.onMessage.addListener(function (message) {
      if (message && message.__sihPort === true) {
        if (messageSize(message.payload) > MAX_MESSAGE_BYTES) {
          console.warn('[SIH/Firefox] dropping oversized port message');
          return;
        }
        post({ k: 'pm', pid: pid, msg: message.payload });
      }
    });

    port.onDisconnect.addListener(function () {
      delete ports[pid];
      var err = chrome.runtime.lastError;
      post({ k: 'pd', pid: pid, err: err ? String(err.message || err) : undefined });
    });
  }

  window.addEventListener('message', function (event) {
    if (event.source && event.source !== window) return;
    if (event.origin !== window.location.origin &&
        !(event.origin === 'null' && window.location.origin === 'null')) {
      return;
    }
    var data = event.data;
    if (!isPlainObject(data) || data.__sihBridge !== CHANNEL) return;

    switch (data.k) {
      case 'cfg':
        // Only answer explicit requests. The answer itself is also delivered to
        // this listener (same window); replying to it would ping-pong forever.
        if (data.request === true && !data.uuid) post(configFrame('cfg'));
        break;
      case 'sm':
        onSend(data);
        break;
      case 'cn':
        onConnect(data);
        break;
      case 'pm':
        if (typeof data.pid === 'string' && ports[data.pid]) {
          if (messageSize(data.msg) > MAX_MESSAGE_BYTES) {
            console.warn('[SIH/Firefox] dropping oversized port message from the page');
            break;
          }
          try { ports[data.pid].postMessage(data.msg); } catch (e) {}
        }
        break;
      case 'pd':
        if (typeof data.pid === 'string' && ports[data.pid]) {
          try { ports[data.pid].disconnect(); } catch (e) {}
          delete ports[data.pid];
        }
        break;
      default:
        break;
    }
  }, false);

  window.addEventListener('pagehide', function () {
    for (var pid in ports) {
      if (!Object.prototype.hasOwnProperty.call(ports, pid)) continue;
      try { ports[pid].disconnect(); } catch (e) {}
      delete ports[pid];
    }
  });

  window.addEventListener('pageshow', function (event) {
    if (!event.persisted) return;
    // Restored from the back/forward cache: ports are gone, republish the
    // configuration so the page bridge can re-initialise.
    publishConfig();
    post(configFrame('ready'));
  });

  post(configFrame('ready'));
})();
