/* Steam Inventory Helper - Firefox port: shared runtime helpers.
 * Prepended by port.py to every script that builds extension origin URLs or
 * calls chrome.runtime.getURL(). Declared with var so the bundle can be loaded
 * into the same world more than once without a redeclaration error.
 *
 * Kept ES5-compatible on purpose: the same file is injected into page worlds
 * (MAIN), content-script worlds and the background event page.
 */
var __SIH_FX_EXTBASE__ = function () {
  try {
    var b = chrome.runtime.getURL('');
    if (b) return String(b).replace(/\/+$/, '');
  } catch (e) {}
  try {
    var d = document.documentElement && document.documentElement.getAttribute('data-sih-fx-base');
    if (d) return String(d).replace(/\/+$/, '');
  } catch (e) {}
  try {
    if (window.__SIH_FX_BASE__) return String(window.__SIH_FX_BASE__).replace(/\/+$/, '');
  } catch (e) {}
  return '';
};
var __SIH_FX_GETURL__ = function (path) {
  var s = path === null || path === undefined ? '' : String(path);
  return __SIH_FX_EXTBASE__() + '/' + s.replace(/^\/+/, '');
};
var __SIH_FX_URL__ = function () {
  var args = Array.prototype.slice.call(arguments);
  var i;
  var out;
  // The Chrome build prefixes urls with the chrome-extension scheme and concats
  // the extension id in front of the path. Firefox serves the package from
  // moz-extension://<uuid>/ and chrome.runtime.id is the add-on id, so the id
  // argument is dropped here. Only the very first argument is ever an id; the
  // check is deliberately strict so a two-part path never loses its head.
  if (args.length > 1 && (args[0] === null || args[0] === undefined || (function (v) {
    if (typeof v !== 'string' || v.charAt(0) === '/') return false;
    var own = '';
    try { own = String(chrome.runtime.id || ''); } catch (e) {}
    return v === own || /^[a-p]{32}$/.test(v) ||
      /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(v) ||
      /^[^@\s]+@[^@\s]+$/.test(v);
  })(args[0]))) {
    args.shift();
  }
  out = __SIH_FX_EXTBASE__();
  for (i = 0; i < args.length; i++) out += args[i] === null || args[i] === undefined ? '' : String(args[i]);
  return out;
};

/* Reads an extension asset (svg icon, sound, locale json) through the
 * background. Firefox does not let web pages fetch() moz-extension:// resources
 * (no CORS headers), while Chrome does allow it for web_accessible_resources.
 *
 * The fetch is cached per document (assets are immutable package files) and
 * concurrent requests for the same URL share one round trip. A short timeout
 * keeps a broken bridge from stalling the injected UI for 20s; the value can be
 * overridden by page code through window.__SIH_FX_ASSET_TIMEOUT_MS__. */
var __SIH_FX_ASSET_TIMEOUT_MS__ = 5000;
var __SIH_FX_FETCH_ASSET__ = (function () {
  var MAX_ENTRIES = 256;
  var cache = Object.create(null);
  var order = [];
  var inflight = Object.create(null);
  var assetMessage = '__SIH_FX_FETCH_ASSET__';

  function timeoutMs() {
    try {
      var o = Number(window.__SIH_FX_ASSET_TIMEOUT_MS__);
      if (isFinite(o) && o > 0) return Math.min(o, 30000);
    } catch (e) {}
    return __SIH_FX_ASSET_TIMEOUT_MS__;
  }

  function store(url, text) {
    if (Object.prototype.hasOwnProperty.call(cache, url)) return;
    cache[url] = text;
    order.push(url);
    while (order.length > MAX_ENTRIES) {
      var old = order.shift();
      delete cache[old];
    }
  }

  function request(url, resolve, reject) {
    var settled = false;
    var timer = null;
    function done(err, text) {
      if (settled) return;
      settled = true;
      if (timer) { clearTimeout(timer); timer = null; }
      if (err) reject(err);
      else resolve(String(text === null || text === undefined ? '' : text));
    }
    timer = setTimeout(function () { done(new Error('asset fetch timed out after ' + timeoutMs() + 'ms: ' + url)); }, timeoutMs());
    try {
      chrome.runtime.sendMessage({ type: assetMessage, url: url }, function (response) {
        var lastError = chrome.runtime && chrome.runtime.lastError;
        if (lastError) { done(new Error(lastError.message || String(lastError))); return; }
        if (response && response.ok) { done(null, response.text); return; }
        done(new Error((response && response.error) || 'asset fetch failed'));
      });
    } catch (e) {
      done(e);
    }
  }

  return function (url) {
    var u = url === null || url === undefined ? '' : String(url);
    if (Object.prototype.hasOwnProperty.call(cache, u)) return Promise.resolve(cache[u]);
    if (inflight[u]) return inflight[u];
    var p = new Promise(function (resolve, reject) {
      request(u, function (text) { store(u, text); resolve(text); }, reject);
    });
    inflight[u] = p;
    var cleanup = function () { delete inflight[u]; };
    p.then(cleanup, cleanup);
    return p;
  };
})();

/* Chrome delivers runtime.sendMessage(runtime.id, message) to the sender's own
 * extension, Firefox treats an explicit receiver id as "another add-on" and the
 * message never arrives. The bundles pass chrome.runtime.id (or a variable
 * holding it) in hundreds of places, which left the popup waiting for answers.
 * Drop that first argument, exactly like Chrome resolves it. */
(function () {
  var rt;
  try { rt = chrome && chrome.runtime; } catch (e) { return; }
  if (!rt) return;
  try {
    if (rt.__sihFxMessagingPatched) return;
    rt.__sihFxMessagingPatched = true;
  } catch (e) {
    return;
  }
  var own = '';
  try { own = String(rt.id || ''); } catch (e) {}

  function looksLikeId(value) {
    return typeof value === 'string' && value.length > 0 &&
      (value === own ||
        /^[a-p]{32}$/.test(value) ||
        /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value));
  }

  /* Chrome serialises runtime.sendMessage payloads as JSON, Firefox uses the
   * structured clone algorithm. Vue's reactive objects are Proxy instances and
   * the structured clone rejects them outright ("Proxy object could not be
   * cloned"), so e.g. the SDA import of a maFile picked through the popup never
   * reached the background. Fall back to a JSON round trip exactly where the
   * structured clone would fail, which is also what Chrome would send. */
  function cloneSafe(value) {
    if (value === null || typeof value !== 'object') return value;
    try {
      if (typeof structuredClone === 'function') {
        structuredClone(value);
        return value;
      }
      return value;
    } catch (e) {}
    try {
      return JSON.parse(JSON.stringify(value));
    } catch (e) {
      return value;
    }
  }

  try {
    var send = rt.sendMessage;
    if (typeof send === 'function') {
      rt.sendMessage = function () {
        var args = Array.prototype.slice.call(arguments);
        if (args.length > 1 && looksLikeId(args[0])) args.shift();
        if (args.length > 0) args[0] = cloneSafe(args[0]);
        return send.apply(rt, args);
      };
    }
  } catch (e) {}

  try {
    var connect = rt.connect;
    if (typeof connect === 'function') {
      rt.connect = function () {
        var args = Array.prototype.slice.call(arguments);
        if (args.length > 1 && looksLikeId(args[0])) args.shift();
        return connect.apply(rt, args);
      };
    }
  } catch (e) {}
})();

/* Chrome hands a CustomEvent detail object to page scripts as a plain object.
 * Firefox passes the content script's object as an Xray wrapper instead and the
 * page throws "Permission denied to access object". SIH publishes its page
 * state this way (CustomEvent 'set-actual-code': SIHLang, wallet, feature flags,
 * so the inventory/listing UI lost window.SIHLang and friends). Clone the detail
 * into the page compartment before dispatch; only content scripts have
 * cloneInto, so the block is a no-op everywhere else. */
(function () {
  try {
    if (typeof cloneInto !== 'function') return;
    var pageWindow = window && window.wrappedJSObject;
    if (!pageWindow) return;
    var CE = window.CustomEvent;
    if (!CE || CE.__sihFxPatched) return;

    function SihCustomEvent(type, init) {
      var opts = init;
      var detail = init && init.detail;
      if (detail !== null && detail !== undefined) {
        try {
          opts = {};
          for (var k in init) {
            if (Object.prototype.hasOwnProperty.call(init, k)) opts[k] = init[k];
          }
          opts.detail = cloneInto(detail, pageWindow, { cloneFunctions: false });
        } catch (e) {
          opts = init;
        }
      }
      return new CE(type, opts);
    }
    SihCustomEvent.prototype = CE.prototype;
    try { SihCustomEvent.__sihFxPatched = true; } catch (e) {}
    try {
      window.CustomEvent = SihCustomEvent;
    } catch (e) {
      try {
        Object.defineProperty(window, 'CustomEvent', {
          value: SihCustomEvent,
          configurable: true,
          writable: true
        });
      } catch (e2) {}
    }
  } catch (e) {}
})();
