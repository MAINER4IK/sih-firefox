/* Steam Inventory Helper - Firefox port
 * declarativeNetRequest client for contexts that do not own the blocking
 * webRequest listeners (content scripts and extension pages). Every call is
 * forwarded over a runtime port to the background event page, where compat.js
 * holds the real polyfill.
 *
 * The client is installed unconditionally outside the background page. This is
 * deliberate: whether Firefox exposes its own declarativeNetRequest namespace
 * depends on the manifest permission, and the port must keep a single source of
 * truth for rules and for the Chrome origin that core.sih.app requires.
 */
(function () {
  'use strict';

  if (self.__SIH_FX_BACKGROUND__) return;
  if (typeof chrome === 'undefined' || !chrome.runtime) return;

  var PORT_NAME = '__SIH_FX_DNR_PORT__';
  var port = null;
  var seq = 0;
  var pending = Object.create(null);
  var closed = false;

  function ensurePort() {
    if (port && !closed) return port;
    closed = false;
    try {
      port = chrome.runtime.connect({ name: PORT_NAME });
    } catch (e) {
      port = null;
      return null;
    }
    port.onMessage.addListener(function (msg) {
      if (!msg || msg.__sihDnrRes !== true) return;
      var entry = pending[msg.rid];
      if (!entry) return;
      delete pending[msg.rid];
      if (msg.ok) entry.resolve(msg.result);
      else entry.reject(new Error(msg.error || 'declarativeNetRequest call failed'));
      if (entry.callback) {
        try { entry.callback(msg.ok ? msg.result : undefined); } catch (e) {}
      }
    });
    port.onDisconnect.addListener(function () {
      port = null;
      closed = true;
      for (var rid in pending) {
        if (!Object.prototype.hasOwnProperty.call(pending, rid)) continue;
        var entry = pending[rid];
        delete pending[rid];
        entry.reject(new Error('declarativeNetRequest port closed'));
        if (entry.callback) {
          try { entry.callback(undefined); } catch (e) {}
        }
      }
    });
    return port;
  }

  function call(op, arg, callback) {
    var p = ensurePort();
    if (!p) {
      var error = new Error('declarativeNetRequest port is unavailable');
      if (typeof callback === 'function') {
        try { callback(undefined); } catch (e) {}
        return undefined;
      }
      return Promise.reject(error);
    }
    var rid = ++seq;
    var promise = new Promise(function (resolve, reject) {
      pending[rid] = {
        resolve: resolve,
        reject: reject,
        callback: typeof callback === 'function' ? callback : null
      };
      try {
        p.postMessage({ __sihDnr: true, rid: rid, op: op, arg: arg === undefined ? null : arg });
      } catch (e) {
        delete pending[rid];
        reject(e);
      }
    });
    if (typeof callback === 'function') {
      promise.catch(function () { /* the callback already received undefined */ });
      return undefined;
    }
    return promise;
  }

  var api = {
    MAX_NUMBER_OF_DYNAMIC_RULES: 5000,
    MAX_NUMBER_OF_SESSION_RULES: 5000,
    MAX_NUMBER_OF_DYNAMIC_AND_SESSION_RULES: 5000,
    MAX_NUMBER_OF_UNSAFE_DYNAMIC_RULES: 5000,
    MAX_NUMBER_OF_UNSAFE_SESSION_RULES: 5000,
    MAX_NUMBER_OF_ENABLED_STATIC_RULESETS: 1,
    MAX_NUMBER_OF_REGEX_RULES: 1000,
    MAX_NUMBER_OF_STATIC_RULESETS: 1,
    MAX_NUMBER_OF_DISABLED_STATIC_RULES: 0,
    GUARANTEED_MINIMUM_STATIC_RULES: 0,
    DYNAMIC_RULESET_ID: '_dynamic',
    SESSION_RULESET_ID: '_session',
    getDynamicRules: function (cb) { return call('getDynamicRules', null, cb); },
    updateDynamicRules: function (options, cb) { return call('updateDynamicRules', options, cb); },
    getSessionRules: function (cb) { return call('getSessionRules', null, cb); },
    updateSessionRules: function (options, cb) { return call('updateSessionRules', options, cb); },
    getEnabledRulesets: function (cb) { return call('getEnabledRulesets', null, cb); },
    updateEnabledRulesets: function (options, cb) { return call('updateEnabledRulesets', options, cb); },
    isRegexSupported: function (info, cb) { return call('isRegexSupported', info, cb); },
    getMatchedRules: function (filter, cb) { return call('getMatchedRules', filter, cb); },
    getAvailableStaticRuleCount: function (cb) { return call('getAvailableStaticRuleCount', null, cb); },
    onRuleMatchedDebug: {
      addListener: function () {},
      removeListener: function () {},
      hasListener: function () { return false; }
    },
    __sihFx: {
      kind: 'proxy',
      // Test/diagnostic helper; not part of the Chrome API.
      diagnostics: function (cb) { return call('__sihFxDiagnostics', null, cb); }
    }
  };

  try {
    chrome.declarativeNetRequest = api;
  } catch (e) {
    try {
      Object.defineProperty(chrome, 'declarativeNetRequest', {
        value: api,
        configurable: true,
        writable: true
      });
    } catch (e2) {
      // The property is read-only in this context: DNR dependent features then
      // report themselves as unsupported, exactly like an older Chrome build.
      console.error('[SIH/Firefox] cannot install the declarativeNetRequest client:', e2);
    }
  }
})();
