/*
 * Steam Inventory Helper - Firefox port
 * Background compatibility layer (event page).
 *
 * Provides:
 *  - chrome namespace alias / promise-callback compatibility
 *  - absolute icon URLs + basic-only notifications (Firefox limits)
 *  - declarativeNetRequest polyfill backed by blocking webRequest: Chrome
 *    compatible rule semantics (conditions + actions), persistent dynamic rules,
 *    session-lifetime session rules, and the Chrome origin that core.sih.app
 *    expects
 *  - dispatch of "externally connectable" messages and ports that the page
 *    bridge relays from Steam/marketplace pages (Firefox does not allow web
 *    pages to message extensions directly, Chrome does via
 *    externally_connectable.matches).
 *
 * The DNR polyfill is installed by the background page only (port.py loads
 * firefox/background-marker.js first, which sets __SIH_FX_BACKGROUND__).
 * Extension pages and content scripts get firefox/dnr-client.js instead, which
 * forwards every call over a runtime port to this implementation.
 */
(function () {
  'use strict';

  var g = typeof self !== 'undefined' ? self : this;
  if (g.__SIH_FX_COMPAT__) return;
  g.__SIH_FX_COMPAT__ = true;

  if (typeof g.chrome === 'undefined' && typeof g.browser !== 'undefined') {
    g.chrome = g.browser;
  }
  if (typeof g.browser === 'undefined' && typeof g.chrome !== 'undefined') {
    g.browser = g.chrome;
  }

  var EXT_BASE = '';
  var EXT_UUID = '';
  try { EXT_BASE = chrome.runtime.getURL(''); } catch (e) { EXT_BASE = ''; }
  try { EXT_UUID = new URL(EXT_BASE).host; } catch (e) {
    EXT_UUID = '';
    try { EXT_UUID = String(chrome.runtime.id || ''); } catch (e2) {}
  }
  g.__SIH_FX_EXT_BASE__ = EXT_BASE;
  g.__SIH_FX_EXT_UUID__ = EXT_UUID;

  function warnOnce(key, message) {
    g.__SIH_FX_WARNED__ = g.__SIH_FX_WARNED__ || Object.create(null);
    if (g.__SIH_FX_WARNED__[key]) return;
    g.__SIH_FX_WARNED__[key] = true;
    try { console.warn(message); } catch (e) {}
  }

  /* ------------------------------------------------------------------ *
   * 1. Notifications
   * Firefox only supports basic notifications, and iconUrl must be an
   * absolute URL (Chrome accepts a relative path). Several call sites in
   * the bundle pass "assets/icon128.png".
   * ------------------------------------------------------------------ */
  (function patchNotifications() {
    var api = chrome.notifications;
    if (!api || typeof api.create !== 'function' || api.__sihFxPatched) return;
    var originalCreate = api.create.bind(api);

    function absUrl(url) {
      if (!url) return EXT_BASE + 'assets/icon128.png';
      var s = String(url);
      if (/^(https?:|data:|blob:|moz-extension:|chrome-extension:)/i.test(s)) {
        return s.replace(/^chrome-extension:/i, 'moz-extension:');
      }
      return EXT_BASE + s.replace(/^\/+/, '');
    }

    function normalize(options) {
      var out = {};
      if (!options || typeof options !== 'object') options = {};
      for (var k in options) {
        if (Object.prototype.hasOwnProperty.call(options, k)) out[k] = options[k];
      }
      if (out.buttons && out.buttons.length) {
        warnOnce('notification-buttons',
          '[SIH/Firefox] notification buttons are not supported by Firefox; the notification is shown without them');
      }
      out.type = 'basic';
      out.iconUrl = absUrl(out.iconUrl);
      out.title = out.title || 'Steam Inventory Helper';
      out.message = out.message || out.title;
      delete out.items;
      delete out.progress;
      delete out.imageUrl;
      delete out.requireInteraction;
      delete out.buttons;
      delete out.timeoutType;
      return out;
    }

    api.create = function (id, options, callback) {
      if (id && typeof id === 'object') {
        callback = options;
        options = id;
        id = '';
      }
      var opts = normalize(options);
      var safeId = (typeof id === 'string' && id) ? id : 'sih-fx-' + Date.now() + '-' + Math.random().toString(36).slice(2, 8);
      var cb = typeof callback === 'function' ? callback : function () {};
      try {
        return originalCreate(safeId, opts, cb);
      } catch (e) {
        try { cb(safeId); } catch (e2) {}
        return Promise.resolve(safeId);
      }
    };
    try { api.__sihFxPatched = true; } catch (e) {}
  })();

  /* ------------------------------------------------------------------ *
   * 2. WebExtension API bits that are missing or stricter in Firefox
   * ------------------------------------------------------------------ */
  (function patchManagement() {
    // management.getAll() is limited for non-privileged add-ons in Firefox and
    // throws instead of returning a list. The bundle uses it to look for the
    // Steam market helper extension, so an empty list is a safe fallback.
    try {
      var mgmt = chrome.management;
      if (!mgmt || typeof mgmt.getAll !== 'function' || mgmt.__sihFxPatched) return;
      var originalGetAll = mgmt.getAll.bind(mgmt);
      mgmt.getAll = function (callback) {
        var cb = typeof callback === 'function' ? callback : function () {};
        try {
          return originalGetAll(function (list) { cb(list || []); });
        } catch (e) {
          console.warn('[SIH/Firefox] management.getAll failed, returning an empty list:', e);
          try { cb([]); } catch (e2) {}
          return Promise.resolve([]);
        }
      };
      mgmt.__sihFxPatched = true;
    } catch (e) {
      console.warn('[SIH/Firefox] cannot patch management:', e);
    }
  })();

  (function patchMissingEvents() {
    function ensureEvent(api, name) {
      try {
        if (!api || api[name]) return;
        api[name] = {
          addListener: function () {},
          removeListener: function () {},
          hasListener: function () { return false; }
        };
      } catch (e) {}
    }
    ensureEvent(chrome.windows, 'onBoundsChanged');
    ensureEvent(chrome.notifications, 'onButtonClicked');
    ensureEvent(chrome.notifications, 'onPermissionLevelChanged');
  })();

  /* ------------------------------------------------------------------ *
   * 3. declarativeNetRequest polyfill (background only)
   * ------------------------------------------------------------------ */
  var DNR_DIAGNOSTICS = {
    mode: 'unavailable',
    shadowedNative: false,
    sessionStorage: 'none',
    loaded: { dynamic: false, session: false },
    deferredRequests: 0,
    unsupported: [],
    lastError: null
  };
  var DNR_API = null;

  (function installDnrPolyfill() {
    if (!g.__SIH_FX_BACKGROUND__) return;
    if (!chrome.webRequest || typeof chrome.webRequest.onBeforeSendHeaders === 'undefined') {
      DNR_DIAGNOSTICS.mode = 'unavailable';
      DNR_DIAGNOSTICS.lastError = 'webRequest API is not available';
      console.error('[SIH/Firefox] declarativeNetRequest polyfill cannot start: webRequest API is missing');
      return;
    }

    var STORAGE_DYNAMIC = '__sihFxDnrDynamicV2';
    var STORAGE_SESSION = '__sihFxDnrSessionV2';
    var MAX_DYNAMIC = 5000;
    var MAX_SESSION = 5000;
    var MAX_REGEX = 1000;
    var SIH_CLOUD_ORIGIN_RE = /^https:\/\/core\.sih\.app\//;
    var SIH_CHROME_ORIGIN = 'chrome-extension://cmeakgjggjdlcpncigglobpjbkabhmjl';

    var dynamicRules = new Map();
    var sessionRules = new Map();
    var regexCache = new Map();
    var nextAutoId = 100000;
    var loadPromise = null;
    var writeQueue = Promise.resolve();
    var sessionStore = (chrome.storage && chrome.storage.session) ? chrome.storage.session : null;
    DNR_DIAGNOSTICS.sessionStorage = sessionStore ? 'session' : 'local';
    if (!sessionStore) {
      warnOnce('dnr-session-storage',
        '[SIH/Firefox] storage.session is not available; session DNR rules are kept in storage.local ' +
        'and will survive a browser restart on this build');
    }

    /* ---------- storage helpers ---------- */
    function storageArea(kind) {
      if (kind === 'session') return sessionStore || chrome.storage.local;
      return chrome.storage.local;
    }

    function storageGet(kind, key) {
      return new Promise(function (resolve, reject) {
        var area;
        try { area = storageArea(kind); } catch (e) { reject(e); return; }
        if (!area || typeof area.get !== 'function') {
          reject(new Error('storage area ' + kind + ' is unavailable'));
          return;
        }
        try {
          area.get([key], function (result) {
            var err = chrome.runtime.lastError;
            if (err) { reject(new Error(err.message || String(err))); return; }
            resolve(result ? result[key] : undefined);
          });
        } catch (e) {
          reject(e);
        }
      });
    }

    function storageSet(kind, key, value) {
      return new Promise(function (resolve, reject) {
        var area;
        try { area = storageArea(kind); } catch (e) { reject(e); return; }
        if (!area || typeof area.set !== 'function') {
          reject(new Error('storage area ' + kind + ' is unavailable'));
          return;
        }
        var payload = {};
        payload[key] = value;
        try {
          area.set(payload, function () {
            var err = chrome.runtime.lastError;
            if (err) { reject(new Error(err.message || String(err))); return; }
            resolve();
          });
        } catch (e) {
          reject(e);
        }
      });
    }

    function sanitizeRuleList(value, kind) {
      var out = [];
      if (Object.prototype.toString.call(value) !== '[object Array]') return out;
      for (var i = 0; i < value.length; i++) {
        var rule = value[i];
        if (!rule || typeof rule !== 'object' || typeof rule.id !== 'number' || !isFinite(rule.id)) {
          continue;
        }
        if (kind === 'dynamic' && out.length >= MAX_DYNAMIC) break;
        if (kind === 'session' && out.length >= MAX_SESSION) break;
        out.push(rule);
      }
      return out;
    }

    function loadAll() {
      if (loadPromise) return loadPromise;
      loadPromise = Promise.all([
        storageGet('dynamic', STORAGE_DYNAMIC).catch(function (e) {
          DNR_DIAGNOSTICS.lastError = 'cannot read dynamic rules: ' + (e.message || e);
          console.error('[SIH/Firefox] cannot read dynamic declarativeNetRequest rules:', e);
          return [];
        }),
        storageGet('session', STORAGE_SESSION).catch(function (e) {
          DNR_DIAGNOSTICS.lastError = 'cannot read session rules: ' + (e.message || e);
          console.error('[SIH/Firefox] cannot read session declarativeNetRequest rules:', e);
          return [];
        })
      ]).then(function (result) {
        var dynamic = sanitizeRuleList(result[0], 'dynamic');
        var session = sanitizeRuleList(result[1], 'session');
        for (var i = 0; i < dynamic.length; i++) {
          dynamicRules.set(dynamic[i].id, dynamic[i]);
          if (dynamic[i].id >= nextAutoId) nextAutoId = dynamic[i].id + 1;
        }
        for (var j = 0; j < session.length; j++) {
          sessionRules.set(session[j].id, session[j]);
          if (session[j].id >= nextAutoId) nextAutoId = session[j].id + 1;
        }
        DNR_DIAGNOSTICS.loaded.dynamic = true;
        DNR_DIAGNOSTICS.loaded.session = true;
        return { dynamic: dynamic.length, session: session.length };
      });
      return loadPromise;
    }

    function ensureLoaded() {
      return loadAll();
    }

    /* ---------- rule bookkeeping ---------- */
    function toArray(map) {
      var out = [];
      map.forEach(function (v) { out.push(v); });
      return out;
    }

    function noteUnsupported(kind, rule, detail) {
      var id = rule && typeof rule.id === 'number' ? rule.id : '?';
      var key = kind + ':' + id + ':' + detail;
      if (g.__SIH_FX_WARNED__ && g.__SIH_FX_WARNED__[key]) return;
      warnOnce(key, '[SIH/Firefox] declarativeNetRequest ' + kind + ' is not supported: ' +
        detail + ' (rule ' + id + '); the rule is ignored');
      DNR_DIAGNOSTICS.unsupported.push({ kind: kind, ruleId: id, detail: detail });
      if (DNR_DIAGNOSTICS.unsupported.length > 200) DNR_DIAGNOSTICS.unsupported.shift();
    }

    var CONDITION_KEYS = {
      urlFilter: true, regexFilter: true, isUrlFilterCaseSensitive: true,
      resourceTypes: true, excludedResourceTypes: true,
      requestMethods: true, excludedRequestMethods: true,
      initiatorDomains: true, excludedInitiatorDomains: true,
      requestDomains: true, excludedRequestDomains: true,
      tabIds: true, excludedTabIds: true
    };
    var ACTION_TYPES = {
      block: true, redirect: true, allow: true, allowAllRequests: true,
      upgradeScheme: true, modifyHeaders: true
    };
    var HEADER_OPERATIONS = { set: true, append: true, remove: true };

    function ruleUnsupportedReason(rule) {
      var c = (rule && rule.condition) || {};
      for (var k in c) {
        if (!Object.prototype.hasOwnProperty.call(c, k)) continue;
        if (!CONDITION_KEYS[k]) return 'condition "' + k + '"';
      }
      var action = (rule && rule.action) || {};
      if (!ACTION_TYPES[action.type]) return 'action "' + String(action.type) + '"';
      if (action.type === 'redirect') {
        var redirect = action.redirect || {};
        if (redirect.transform) return 'redirect.transform';
        if (redirect.regexSubstitution) return 'redirect.regexSubstitution';
        if (!redirect.url) return 'redirect without url';
      }
      if (action.type === 'modifyHeaders') {
        if (action.responseHeaders && action.responseHeaders.length) return 'responseHeaders';
        var req = action.requestHeaders || [];
        for (var i = 0; i < req.length; i++) {
          var op = req[i] || {};
          if (!HEADER_OPERATIONS[op.operation]) return 'header operation "' + String(op.operation) + '"';
        }
      }
      return null;
    }

    function typeOf(details) {
      var map = {
        main_frame: 'main_frame', sub_frame: 'sub_frame', stylesheet: 'stylesheet',
        script: 'script', image: 'image', imageset: 'image', font: 'font',
        object: 'object', object_subrequest: 'object', xmlhttprequest: 'xmlhttprequest',
        ping: 'ping', beacon: 'ping', csp_report: 'csp_report', media: 'media',
        websocket: 'websocket', webtransport: 'webtransport', webbundle: 'webbundle',
        web_manifest: 'web_manifest', speculative: 'speculative',
        xml_dtd: 'other', xbl: 'other', other: 'other'
      };
      return map[details.type] || 'other';
    }

    function hostOf(url) {
      try { return new URL(url).hostname.toLowerCase(); } catch (e) { return ''; }
    }

    function normalizeDomain(domain) {
      var s = String(domain == null ? '' : domain).toLowerCase().trim();
      if (s.charAt(0) === '.') s = s.slice(1);
      return s;
    }

    function domainMatches(entry, host) {
      var d = normalizeDomain(entry);
      if (!d) return false;
      if (d === '*') return true;
      return host === d || (host.length > d.length && host.slice(-(d.length + 1)) === '.' + d);
    }

    function domainListMatches(list, hosts) {
      if (!list || !list.length) return true;
      for (var i = 0; i < list.length; i++) {
        for (var j = 0; j < hosts.length; j++) {
          if (domainMatches(list[i], hosts[j])) return true;
        }
      }
      return false;
    }

    function domainListExcludes(list, hosts) {
      if (!list || !list.length) return false;
      for (var i = 0; i < list.length; i++) {
        for (var j = 0; j < hosts.length; j++) {
          if (domainMatches(list[i], hosts[j])) return true;
        }
      }
      return false;
    }

    function initiatorHosts(details) {
      var url = details.initiator || details.documentUrl || details.originUrl || '';
      var hosts = [];
      var host = url ? hostOf(url) : '';
      if (host) hosts.push(host);
      // Chrome compares the initiator host against conditions such as
      // initiatorDomains: [chrome.runtime.id]. In Firefox the moz-extension host
      // is a UUID, so accept both the UUID and the add-on id for extension URLs.
      try {
        if (host && (host === EXT_UUID || EXT_BASE.indexOf('://' + host + '/') >= 0)) {
          var addonId = String(chrome.runtime.id || '').toLowerCase();
          if (addonId && hosts.indexOf(addonId) < 0) hosts.push(addonId);
        }
      } catch (e) {}
      try {
        if (host && String(chrome.runtime.id || '').toLowerCase() === host && EXT_UUID &&
            hosts.indexOf(String(EXT_UUID).toLowerCase()) < 0) {
          hosts.push(String(EXT_UUID).toLowerCase());
        }
      } catch (e) {}
      return hosts;
    }

    function escapeRe(s) {
      return String(s).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    }

    function urlFilterToRegex(filter, caseSensitive) {
      var key = 'f:' + (caseSensitive ? '1' : '0') + ':' + filter;
      if (regexCache.has(key)) return regexCache.get(key);
      var s = String(filter);
      var prefix = '';
      var suffix = '';
      if (s.indexOf('||') === 0) {
        prefix = '^[a-z][a-z0-9+.-]*://([^/?#]+\\.)?';
        s = s.slice(2);
      } else if (s.charAt(0) === '|') {
        prefix = '^';
        s = s.slice(1);
      }
      if (s.charAt(s.length - 1) === '|') {
        suffix = '$';
        s = s.slice(0, -1);
      }
      var parts = s.split('*');
      var body = '';
      for (var i = 0; i < parts.length; i++) {
        if (i) body += '.*';
        var chunk = parts[i].split('^');
        for (var j = 0; j < chunk.length; j++) {
          if (j) body += '(?:[^a-zA-Z0-9_.%-]|$)';
          body += escapeRe(chunk[j]);
        }
      }
      var re;
      try { re = new RegExp(prefix + body + suffix, caseSensitive ? '' : 'i'); } catch (e) { re = null; }
      regexCache.set(key, re);
      return re;
    }

    function conditionUrlMatches(c, url) {
      var caseSensitive = c.isUrlFilterCaseSensitive === true;
      if (c.regexFilter) {
        var key = 'r:' + (caseSensitive ? '1' : '0') + ':' + c.regexFilter;
        var re = regexCache.get(key);
        if (re === undefined) {
          try { re = new RegExp(c.regexFilter, caseSensitive ? '' : 'i'); } catch (e) {
            re = null;
            noteUnsupported('condition', { id: -1 }, 'invalid regexFilter "' + c.regexFilter + '"');
          }
          regexCache.set(key, re);
        }
        return !!re && re.test(url);
      }
      if (c.urlFilter) {
        var filterRe = urlFilterToRegex(c.urlFilter, caseSensitive);
        return !!filterRe && filterRe.test(url);
      }
      return true;
    }

    function ruleMatches(rule, details) {
      var c = rule.condition || {};
      var url = details.url || '';
      if (!conditionUrlMatches(c, url)) return false;

      var type = typeOf(details);
      if (c.resourceTypes && c.resourceTypes.length && c.resourceTypes.indexOf(type) < 0) return false;
      if (c.excludedResourceTypes && c.excludedResourceTypes.length && c.excludedResourceTypes.indexOf(type) >= 0) return false;

      if (c.requestMethods && c.requestMethods.length) {
        var method = String(details.method || 'GET').toUpperCase();
        if (c.requestMethods.indexOf(method) < 0) return false;
      }
      if (c.excludedRequestMethods && c.excludedRequestMethods.length) {
        var exMethod = String(details.method || 'GET').toUpperCase();
        if (c.excludedRequestMethods.indexOf(exMethod) >= 0) return false;
      }

      var hosts = [hostOf(url)];
      if ((c.requestDomains && c.requestDomains.length) || (c.excludedRequestDomains && c.excludedRequestDomains.length)) {
        if (!domainListMatches(c.requestDomains, hosts)) return false;
        if (domainListExcludes(c.excludedRequestDomains, hosts)) return false;
      }

      if ((c.initiatorDomains && c.initiatorDomains.length) ||
          (c.excludedInitiatorDomains && c.excludedInitiatorDomains.length)) {
        var ini = initiatorHosts(details);
        if (!domainListMatches(c.initiatorDomains, ini)) return false;
        if (domainListExcludes(c.excludedInitiatorDomains, ini)) return false;
      }

      if (c.tabIds && c.tabIds.length && c.tabIds.indexOf(details.tabId) < 0) return false;
      if (c.excludedTabIds && c.excludedTabIds.length && c.excludedTabIds.indexOf(details.tabId) >= 0) return false;

      return true;
    }

    function activeRules() {
      return toArray(sessionRules).concat(toArray(dynamicRules));
    }

    function priorityOf(rule) {
      var p = Number(rule.priority);
      return isFinite(p) && p > 0 ? p : 1;
    }

    function applyHeaderOps(headers, ops) {
      var changed = false;
      for (var i = 0; i < ops.length; i++) {
        var op = ops[i] || {};
        var name = String(op.header || '');
        if (!name) continue;
        var lower = name.toLowerCase();
        var idx = -1;
        for (var j = 0; j < headers.length; j++) {
          if (String(headers[j].name || '').toLowerCase() === lower) { idx = j; break; }
        }
        if (op.operation === 'remove') {
          if (idx >= 0) { headers.splice(idx, 1); changed = true; }
        } else if (op.operation === 'set') {
          if (idx >= 0) { headers[idx] = { name: headers[idx].name, value: String(op.value == null ? '' : op.value) }; }
          else { headers.push({ name: name, value: String(op.value == null ? '' : op.value) }); }
          changed = true;
        } else if (op.operation === 'append') {
          headers.push({ name: name, value: String(op.value == null ? '' : op.value) });
          changed = true;
        }
      }
      return changed;
    }

    function redirectUrlFor(rule, url) {
      var action = rule.action || {};
      if (action.type === 'upgradeScheme') {
        if (/^http:/i.test(url)) return url.replace(/^http:/i, 'https:');
        return null;
      }
      var redirect = action.redirect || {};
      if (!redirect.url) return null;
      var target = String(redirect.url);
      try {
        var parsed = new URL(target);
        if (!/^(https?|wss?):$/i.test(parsed.protocol) && parsed.protocol !== 'moz-extension:') return null;
      } catch (e) {
        noteUnsupported('action', rule, 'redirect target is not an absolute URL');
        return null;
      }
      return target;
    }

    /* Group rules by priority, highest first, and evaluate in Chrome's action
     * precedence order. modifyHeaders from higher priorities are collected even
     * if a lower-priority allow/block stops the evaluation, like Chrome does. */
    function evaluate(details) {
      var candidates = activeRules();
      if (!candidates.length) return null;
      var matched = [];
      for (var i = 0; i < candidates.length; i++) {
        var unsupported = ruleUnsupportedReason(candidates[i]);
        if (unsupported) {
          noteUnsupported('rule', candidates[i], unsupported);
          continue;
        }
        if (ruleMatches(candidates[i], details)) matched.push(candidates[i]);
      }
      if (!matched.length) return null;
      matched.sort(function (a, b) { return priorityOf(b) - priorityOf(a); });

      var headerOps = [];
      var result = { headerOps: headerOps, blocked: false, redirectUrl: null, allowed: false };
      var index = 0;
      while (index < matched.length) {
        var priority = priorityOf(matched[index]);
        var group = [];
        while (index < matched.length && priorityOf(matched[index]) === priority) {
          group.push(matched[index]);
          index++;
        }
        var allow = null, block = null, redirect = null, mods = [];
        for (var k = 0; k < group.length; k++) {
          var type = (group[k].action || {}).type;
          if (type === 'allow' || type === 'allowAllRequests') allow = group[k];
          else if (type === 'block') block = group[k];
          else if (type === 'redirect' || type === 'upgradeScheme') {
            if (!redirect) redirect = group[k];
          } else if (type === 'modifyHeaders') mods.push(group[k]);
        }
        if (allow) {
          if ((allow.action || {}).type === 'allowAllRequests') {
            noteUnsupported('action', allow, 'allowAllRequests is approximated as allow');
          }
          result.allowed = true;
          break;
        }
        if (block) { result.blocked = true; break; }
        if (redirect) {
          var target = redirectUrlFor(redirect, details.url);
          if (target) { result.redirectUrl = target; break; }
        }
        for (var m = 0; m < mods.length; m++) {
          var ops = (mods[m].action || {}).requestHeaders || [];
          for (var o = 0; o < ops.length; o++) headerOps.push(ops[o]);
        }
      }
      return result;
    }

    function noteNotReady(url) {
      DNR_DIAGNOSTICS.deferredRequests++;
      warnOnce('dnr-not-ready',
        '[SIH/Firefox] a webRequest was processed before declarativeNetRequest rules finished loading; ' +
        'the rules are not applied to it (request: ' + url + ')');
    }

    /* ---------- webRequest listeners ---------- */
    function onBeforeRequest(details) {
      if (!DNR_DIAGNOSTICS.loaded.dynamic || !DNR_DIAGNOSTICS.loaded.session) {
        noteNotReady(details.url);
        return;
      }
      var decision = evaluate(details);
      if (!decision) return;
      if (decision.blocked) return { cancel: true };
      if (decision.redirectUrl) return { redirectUrl: decision.redirectUrl };
    }

    function onBeforeSendHeaders(details) {
      var headers = details.requestHeaders || [];
      var changed = false;

      // core.sih.app accepts the Chrome extension origin only: Chrome sends
      // "Origin: chrome-extension://<id>", Firefox sends "moz-extension://<uuid>"
      // and the server answers 404/500. This part does not depend on any rule,
      // so it is applied even before the rule store finishes loading.
      if (SIH_CLOUD_ORIGIN_RE.test(details.url)) {
        if (applyHeaderOps(headers, [{ header: 'Origin', operation: 'set', value: SIH_CHROME_ORIGIN }])) {
          changed = true;
        }
      }

      if (!DNR_DIAGNOSTICS.loaded.dynamic || !DNR_DIAGNOSTICS.loaded.session) {
        noteNotReady(details.url);
        return changed ? { requestHeaders: headers } : undefined;
      }
      var decision = evaluate(details);
      if (decision && decision.headerOps.length) {
        if (applyHeaderOps(headers, decision.headerOps)) changed = true;
      }
      return changed ? { requestHeaders: headers } : undefined;
    }

    var listenersRegistered = { onBeforeRequest: false, onBeforeSendHeaders: false };
    try {
      chrome.webRequest.onBeforeRequest.addListener(onBeforeRequest, { urls: ['<all_urls>'] }, ['blocking']);
      listenersRegistered.onBeforeRequest = true;
    } catch (e) {
      DNR_DIAGNOSTICS.lastError = 'cannot register onBeforeRequest: ' + (e.message || e);
      console.error('[SIH/Firefox] cannot register blocking onBeforeRequest:', e);
    }
    try {
      chrome.webRequest.onBeforeSendHeaders.addListener(onBeforeSendHeaders, { urls: ['<all_urls>'] }, ['blocking', 'requestHeaders']);
      listenersRegistered.onBeforeSendHeaders = true;
    } catch (e) {
      DNR_DIAGNOSTICS.lastError = 'cannot register onBeforeSendHeaders: ' + (e.message || e);
      console.error('[SIH/Firefox] cannot register blocking onBeforeSendHeaders:', e);
    }
    DNR_DIAGNOSTICS.listeners = listenersRegistered;
    if (!listenersRegistered.onBeforeRequest || !listenersRegistered.onBeforeSendHeaders) {
      DNR_DIAGNOSTICS.mode = 'degraded';
    }

    /* ---------- public API ---------- */
    function callbackResult(callback, value, error) {
      if (typeof callback !== 'function') return;
      try {
        if (error) {
          try { chrome.runtime.lastError = { message: String(error.message || error) }; } catch (e) {}
        }
        callback(value);
      } catch (e) {
        console.error('[SIH/Firefox] declarativeNetRequest callback failed:', e);
      } finally {
        try { delete chrome.runtime.lastError; } catch (e2) {}
      }
    }

    function updateMap(kind, options) {
      return ensureLoaded().then(function () {
        return new Promise(function (resolve, reject) {
          writeQueue = writeQueue.then(function () {
            var map = new Map(kind === 'dynamic' ? dynamicRules : sessionRules);
            var remove = (options && options.removeRuleIds) || [];
            for (var i = 0; i < remove.length; i++) map.delete(remove[i]);
            var add = (options && options.addRules) || [];
            for (var j = 0; j < add.length; j++) {
              var rule = add[j];
              if (!rule || typeof rule !== 'object') continue;
              var copy = {};
              for (var key in rule) {
                if (Object.prototype.hasOwnProperty.call(rule, key)) copy[key] = rule[key];
              }
              if (typeof copy.id !== 'number' || !isFinite(copy.id) || copy.id < 1) {
                copy.id = nextAutoId++;
                warnOnce('dnr-auto-id', '[SIH/Firefox] a declarativeNetRequest rule without a valid id was ' +
                  'assigned id ' + copy.id);
              }
              if (copy.id >= nextAutoId) nextAutoId = copy.id + 1;
              map.set(copy.id, copy);
              var unsupported = ruleUnsupportedReason(copy);
              if (unsupported) noteUnsupported('rule', copy, unsupported);
            }
            var max = kind === 'dynamic' ? MAX_DYNAMIC : MAX_SESSION;
            if (map.size > max) {
              reject(new Error('Too many ' + kind + ' rules: ' + map.size + ' (maximum ' + max + ')'));
              return;
            }
            var list = toArray(map);
            return storageSet(kind, kind === 'dynamic' ? STORAGE_DYNAMIC : STORAGE_SESSION, list).then(function () {
              if (kind === 'dynamic') dynamicRules = map;
              else sessionRules = map;
              resolve();
            });
          }).catch(function (error) {
            DNR_DIAGNOSTICS.lastError = kind + ' rules update failed: ' + (error.message || error);
            console.error('[SIH/Firefox] cannot persist ' + kind + ' declarativeNetRequest rules:', error);
            reject(error);
          });
        });
      });
    }

    function getRules(kind, callback) {
      var p = ensureLoaded().then(function () {
        return toArray(kind === 'dynamic' ? dynamicRules : sessionRules);
      });
      if (typeof callback === 'function') {
        p.then(
          function (rules) { callbackResult(callback, rules, null); },
          function (error) { callbackResult(callback, undefined, error); }
        );
        return undefined;
      }
      return p;
    }

    var api = {
      MAX_NUMBER_OF_DYNAMIC_RULES: MAX_DYNAMIC,
      MAX_NUMBER_OF_SESSION_RULES: MAX_SESSION,
      MAX_NUMBER_OF_DYNAMIC_AND_SESSION_RULES: MAX_DYNAMIC,
      MAX_NUMBER_OF_UNSAFE_DYNAMIC_RULES: MAX_DYNAMIC,
      MAX_NUMBER_OF_UNSAFE_SESSION_RULES: MAX_SESSION,
      MAX_NUMBER_OF_ENABLED_STATIC_RULESETS: 1,
      MAX_NUMBER_OF_REGEX_RULES: MAX_REGEX,
      MAX_NUMBER_OF_STATIC_RULESETS: 1,
      MAX_NUMBER_OF_DISABLED_STATIC_RULES: 0,
      GUARANTEED_MINIMUM_STATIC_RULES: 0,
      DYNAMIC_RULESET_ID: '_dynamic',
      SESSION_RULESET_ID: '_session',
      getDynamicRules: function (callback) { return getRules('dynamic', callback); },
      updateDynamicRules: function (options, callback) {
        var p = updateMap('dynamic', options);
        if (typeof callback === 'function') {
          p.then(function () { callbackResult(callback, undefined, null); },
                 function (e) { callbackResult(callback, undefined, e); });
          return undefined;
        }
        return p;
      },
      getSessionRules: function (callback) { return getRules('session', callback); },
      updateSessionRules: function (options, callback) {
        var p = updateMap('session', options);
        if (typeof callback === 'function') {
          p.then(function () { callbackResult(callback, undefined, null); },
                 function (e) { callbackResult(callback, undefined, e); });
          return undefined;
        }
        return p;
      },
      getEnabledRulesets: function (callback) {
        callbackResult(callback, [], null);
        if (typeof callback === 'function') return undefined;
        return Promise.resolve([]);
      },
      updateEnabledRulesets: function (options, callback) {
        callbackResult(callback, undefined, null);
        if (typeof callback === 'function') return undefined;
        return Promise.resolve();
      },
      isRegexSupported: function (info, callback) {
        var supported = true;
        try { new RegExp((info && info.regex) || ''); } catch (e) { supported = false; }
        var res = { isSupported: supported };
        callbackResult(callback, res, null);
        if (typeof callback === 'function') return undefined;
        return Promise.resolve(res);
      },
      getMatchedRules: function (filter, callback) {
        var res = { rulesMatchedInfo: [] };
        callbackResult(callback, res, null);
        if (typeof callback === 'function') return undefined;
        return Promise.resolve(res);
      },
      getAvailableStaticRuleCount: function (callback) {
        callbackResult(callback, 0, null);
        if (typeof callback === 'function') return undefined;
        return Promise.resolve(0);
      },
      onRuleMatchedDebug: {
        addListener: function () {},
        removeListener: function () {},
        hasListener: function () { return false; }
      },
      __sihFx: {
        kind: 'polyfill',
        version: 2,
        diagnostics: function () {
          return {
            mode: DNR_DIAGNOSTICS.mode,
            shadowedNative: DNR_DIAGNOSTICS.shadowedNative,
            sessionStorage: DNR_DIAGNOSTICS.sessionStorage,
            loaded: { dynamic: DNR_DIAGNOSTICS.loaded.dynamic, session: DNR_DIAGNOSTICS.loaded.session },
            deferredRequests: DNR_DIAGNOSTICS.deferredRequests,
            listeners: listenersRegistered,
            lastError: DNR_DIAGNOSTICS.lastError,
            counts: { dynamic: dynamicRules.size, session: sessionRules.size },
            unsupported: DNR_DIAGNOSTICS.unsupported.slice(0)
          };
        },
        ready: function () { return ensureLoaded(); }
      }
    };

    // The polyfill must own the API regardless of whether Firefox exposes a
    // native declarativeNetRequest (it does when the permission is present).
    // Relying on the absence of the permission made the Origin fix silently
    // disappear; shadowing the namespace is deterministic and testable.
    if (DNR_DIAGNOSTICS.mode !== 'degraded') DNR_DIAGNOSTICS.mode = 'polyfill';
    var shadowed = false;
    try {
      chrome.declarativeNetRequest = api;
      shadowed = chrome.declarativeNetRequest === api;
    } catch (e) {}
    if (!shadowed) {
      try {
        Object.defineProperty(chrome, 'declarativeNetRequest', {
          value: api,
          configurable: true,
          writable: true
        });
        shadowed = true;
      } catch (e2) {
        DNR_DIAGNOSTICS.lastError = 'cannot replace the native declarativeNetRequest API: ' +
          (e2.message || e2);
        console.error('[SIH/Firefox] the native declarativeNetRequest API could not be replaced. ' +
          'Rules requested by the extension go to the native API; the port applies the ' +
          'core.sih.app Origin rewrite and its own dynamic/session rules, but rules stored ' +
          'natively are not visible to the polyfill.', e2);
      }
    }
    DNR_DIAGNOSTICS.shadowedNative = shadowed;
    DNR_API = api;
    g.__SIH_FX_DNR_DIAGNOSTICS__ = api.__sihFx.diagnostics;
    g.__SIH_FX_DNR_READY__ = api.__sihFx.ready();

    ensureLoaded().then(function (counts) {
      if (counts.dynamic || counts.session) {
        console.info('[SIH/Firefox] declarativeNetRequest rules restored: ' +
          counts.dynamic + ' dynamic, ' + counts.session + ' session');
      }
    }, function (e) {
      console.error('[SIH/Firefox] declarativeNetRequest rule restore failed:', e);
    });
  })();

  /* ------------------------------------------------------------------ *
   * 4. DNR calls relayed from content scripts / extension pages.
   * Those contexts cannot rewrite headers themselves in Firefox, so the
   * port client in firefox/dnr-client.js sends every call here.
   * ------------------------------------------------------------------ */
  var DNR_PORT_NAME = '__SIH_FX_DNR_PORT__';
  chrome.runtime.onConnect.addListener(function (port) {
    if (!port || port.name !== DNR_PORT_NAME) return;
    port.onMessage.addListener(function (msg) {
      if (!msg || msg.__sihDnr !== true) return;
      var api = chrome.declarativeNetRequest;
      var rid = msg.rid;
      var done = false;
      function reply(ok, value) {
        if (done) return;
        done = true;
        try {
          port.postMessage(ok
            ? { __sihDnrRes: true, rid: rid, ok: true, result: value === undefined ? null : value }
            : { __sihDnrRes: true, rid: rid, ok: false, error: String((value && value.message) || value) });
        } catch (e) {}
      }
      if (msg.op === '__sihFxDiagnostics') {
        reply(true, DNR_API && DNR_API.__sihFx ? DNR_API.__sihFx.diagnostics() : { mode: 'unavailable' });
        return;
      }
      var fn = api && api[msg.op];
      if (typeof fn !== 'function') {
        reply(false, 'Unsupported declarativeNetRequest method: ' + msg.op);
        return;
      }
      try {
        var result = fn.call(api, msg.arg, function (value) { reply(true, value); });
        if (result && typeof result.then === 'function') {
          result.then(function (value) { reply(true, value); }, function (e) { reply(false, e); });
        }
      } catch (e) {
        reply(false, e);
      }
    });
  });

  /* ------------------------------------------------------------------ *
   * 5. externally connectable emulation
   * ------------------------------------------------------------------ */
  var EXT_MESSAGE_LISTENERS = new Set();
  var EXT_CONNECT_LISTENERS = new Set();
  var PORT_PREFIX = '__SIH_FX_EXT_PORT__';
  var MAX_EXTERNAL_MESSAGE_BYTES = 8 * 1024 * 1024;

  /* Extension assets (svg icons, locale json) cannot be fetched by web pages
   * in Firefox: moz-extension:// responses carry no CORS headers, so
   * window.fetch() from the page world fails with a NetworkError. Page-world
   * code (the injected Angular UI) asks the background for the text instead;
   * package files are immutable, so the text is cached here. */
  var ASSET_MESSAGE = '__SIH_FX_FETCH_ASSET__';
  var ASSET_CACHE_MAX = 256;
  var assetCache = new Map();

  function readExtensionAsset(url, sendResponse) {
    function reply(payload) {
      try { sendResponse(payload); } catch (e) {}
    }
    var u = String(url == null ? '' : url);
    if (!EXT_BASE || u.indexOf(EXT_BASE) !== 0) {
      reply({ ok: false, error: 'not an extension asset' });
      return;
    }
    try {
      var parsed = new URL(u);
      parsed.pathname = parsed.pathname.replace(/\/{2,}/g, '/');
      u = parsed.href;
    } catch (e) { /* keep the original string */ }
    if (assetCache.has(u)) {
      var cached = assetCache.get(u);
      reply({ ok: true, text: cached, cached: true });
      return;
    }
    try {
      fetch(u).then(function (response) {
        if (!response || !response.ok) {
          throw new Error('HTTP ' + (response ? response.status : '0'));
        }
        return response.text();
      }).then(function (text) {
        var value = String(text == null ? '' : text);
        assetCache.set(u, value);
        if (assetCache.size > ASSET_CACHE_MAX) {
          assetCache.delete(assetCache.keys().next().value);
        }
        reply({ ok: true, text: value });
      }).catch(function (e) {
        reply({ ok: false, error: String((e && e.message) || e) });
      });
    } catch (e) {
      reply({ ok: false, error: String((e && e.message) || e) });
    }
  }

  g.__SIH_ON_EXTERNAL__ = function (fn) {
    if (typeof fn === 'function') EXT_MESSAGE_LISTENERS.add(fn);
  };
  g.__SIH_OFF_EXTERNAL__ = function (fn) { EXT_MESSAGE_LISTENERS.delete(fn); };
  g.__SIH_ON_EXTERNAL_CONNECT__ = function (fn) {
    if (typeof fn === 'function') EXT_CONNECT_LISTENERS.add(fn);
  };
  g.__SIH_OFF_EXTERNAL_CONNECT__ = function (fn) { EXT_CONNECT_LISTENERS.delete(fn); };

  chrome.runtime.onMessage.addListener(function (message, sender, sendResponse) {
    if (message) {
      var inner = message.__sihExternal === true ? message.payload : message;
      if (inner && inner.type === ASSET_MESSAGE) {
        readExtensionAsset(inner.url, sendResponse);
        return true;
      }
    }
    if (!message || message.__sihExternal !== true) return;
    try {
      var size = JSON.stringify(message.payload === undefined ? null : message.payload).length;
      if (size > MAX_EXTERNAL_MESSAGE_BYTES) {
        console.warn('[SIH/Firefox] dropping oversized external message (' + size + ' bytes)');
        sendResponse({ __sihFxError: 'message too large' });
        return;
      }
    } catch (e) { /* non-serialisable payloads are rejected by the browser */ }

    var senderInfo = {};
    if (sender && typeof sender === 'object') {
      for (var k in sender) {
        if (Object.prototype.hasOwnProperty.call(sender, k)) senderInfo[k] = sender[k];
      }
    }
    senderInfo.url = message.__pageUrl || senderInfo.url;
    senderInfo.origin = message.__pageOrigin || senderInfo.origin;
    senderInfo.external = true;
    if (!senderInfo.id && message.__fromExtensionId) senderInfo.id = message.__fromExtensionId;

    var async = false;
    var listeners = Array.from(EXT_MESSAGE_LISTENERS);
    for (var i = 0; i < listeners.length; i++) {
      try {
        if (listeners[i](message.payload, senderInfo, sendResponse) === true) async = true;
      } catch (e) {
        console.error('[SIH/Firefox] external message listener failed', e);
      }
    }
    return async;
  });

  function makePortEvent() {
    return {
      __listeners: [],
      addListener: function (fn) {
        if (typeof fn === 'function' && this.__listeners.indexOf(fn) < 0) this.__listeners.push(fn);
      },
      removeListener: function (fn) {
        var i = this.__listeners.indexOf(fn);
        if (i >= 0) this.__listeners.splice(i, 1);
      },
      hasListener: function (fn) { return this.__listeners.indexOf(fn) >= 0; },
      __fire: function (arg) {
        var copy = this.__listeners.slice();
        for (var i = 0; i < copy.length; i++) {
          try { copy[i](arg); } catch (e) { console.error('[SIH/Firefox] port listener failed', e); }
        }
      }
    };
  }

  chrome.runtime.onConnect.addListener(function (realPort) {
    if (!realPort || typeof realPort.name !== 'string') return;
    if (realPort.name.indexOf(PORT_PREFIX) !== 0) return;

    var meta = {};
    try {
      meta = JSON.parse(decodeURIComponent(realPort.name.slice(PORT_PREFIX.length))) || {};
    } catch (e) { meta = {}; }

    var onMessage = makePortEvent();
    var onDisconnect = makePortEvent();
    var sender = {};
    if (realPort.sender && typeof realPort.sender === 'object') {
      for (var k in realPort.sender) {
        if (Object.prototype.hasOwnProperty.call(realPort.sender, k)) sender[k] = realPort.sender[k];
      }
    }
    if (meta.url) sender.url = meta.url;
    if (meta.origin) sender.origin = meta.origin;
    sender.external = true;

    var wrapped = {
      name: meta.name || '',
      sender: sender,
      onMessage: onMessage,
      onDisconnect: onDisconnect,
      postMessage: function (msg) {
        try { realPort.postMessage({ __sihPort: true, payload: msg }); } catch (e) {}
      },
      disconnect: function () {
        try { realPort.disconnect(); } catch (e) {}
      }
    };

    realPort.onMessage.addListener(function (msg) {
      if (!msg || msg.__sihPort !== true) return;
      onMessage.__fire(msg.payload);
    });
    realPort.onDisconnect.addListener(function () {
      var err = chrome.runtime.lastError;
      onDisconnect.__fire(realPort);
      try { if (err) console.debug('[SIH/Firefox] external port closed:', err.message); } catch (e) {}
    });

    var listeners = Array.from(EXT_CONNECT_LISTENERS);
    for (var i = 0; i < listeners.length; i++) {
      try { listeners[i](wrapped); } catch (e) { console.error('[SIH/Firefox] external connect listener failed', e); }
    }
  });
})();
