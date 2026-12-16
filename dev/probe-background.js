/* TEMPORARY DEBUG PROBE - not part of the port, removed after the SDA Google
 * sync investigation. Logs the popup<->background port traffic, tab calls,
 * cookie queries, DNR rule updates and the core.sih.app request headers of the
 * background page to stdout. */
(function () {
  var log = function () {
    try {
      console.log('[PROBE] ' + Array.prototype.map.call(arguments, function (a) {
        return typeof a === 'string' ? a : JSON.stringify(a);
      }).join(' '));
    } catch (e) {}
  };

  try {
    var oc = chrome.runtime.onConnect;
    var origAdd = oc.addListener.bind(oc);
    oc.addListener = function (fn) {
      return origAdd(function (port) {
        log('onConnect', port.name);
        try {
          var pm = port.postMessage;
          port.postMessage = function (m) { log('port->page', m); return pm.apply(port, arguments); };
          port.onMessage.addListener(function (m) { log('port<-page', m); });
        } catch (e) { log('port hook failed', String(e)); }
        return fn.apply(this, arguments);
      });
    };
    log('onConnect hooked');
  } catch (e) { log('onConnect hook failed', String(e)); }

  try {
    var tc = chrome.tabs.create;
    chrome.tabs.create = function () { log('tabs.create', arguments[0]); return tc.apply(chrome.tabs, arguments); };
    var tr = chrome.tabs.remove;
    chrome.tabs.remove = function () { log('tabs.remove', arguments[0]); return tr.apply(chrome.tabs, arguments); };
    log('tabs hooked');
  } catch (e) { log('tabs hook failed', String(e)); }

  try {
    var of = self.fetch;
    self.fetch = function (input, init) {
      var url = typeof input === 'string' ? input : (input && input.url);
      var isSih = url && url.indexOf('core.sih.app') !== -1;
      var p = of.apply(this, arguments);
      if (!isSih) return p;
      return p.then(function (res) {
        try {
          res.clone().text().then(function (t) {
            log('fetch', url, res.status, String(t).slice(0, 260));
          }).catch(function () {});
        } catch (e) {}
        return res;
      }, function (err) {
        log('fetch failed', url, String(err));
        throw err;
      });
    };
    log('fetch hooked');
  } catch (e) { log('fetch hook failed', String(e)); }

  try {
    var cg = chrome.cookies.getAll.bind(chrome.cookies);
    chrome.cookies.getAll = function (details, cb) {
      var wrapped = function (list) {
        log('cookies.getAll', details, (list || []).map(function (c) { return c.name; }));
        if (typeof cb === 'function') cb(list);
      };
      try { return cg(details, wrapped); } catch (e) { log('cookies.getAll failed', String(e)); }
    };
  } catch (e) { log('cookies hook failed', String(e)); }

  try {
    var dnr = chrome.declarativeNetRequest;
    if (dnr && typeof dnr.updateDynamicRules === 'function') {
      var udr = dnr.updateDynamicRules.bind(dnr);
      dnr.updateDynamicRules = function (options, cb) {
        log('DNR.updateDynamicRules', options);
        return udr(options, cb);
      };
      log('DNR hooked');
    } else {
      log('DNR missing');
    }
  } catch (e) { log('DNR hook failed', String(e)); }

  try {
    chrome.webRequest.onBeforeSendHeaders.addListener(
      function (d) {
        if (d.url.indexOf('core.sih.app') === -1) return undefined;
        var cookie = (d.requestHeaders || []).filter(function (h) { return String(h.name).toLowerCase() === 'cookie'; });
        log('beforeSendHeaders', d.url, cookie);
        return undefined;
      },
      { urls: ['https://core.sih.app/*'] },
      ['blocking', 'requestHeaders']
    );
    chrome.webRequest.onSendHeaders.addListener(
      function (d) {
        if (d.url.indexOf('core.sih.app') === -1) return;
        var cookie = (d.requestHeaders || []).filter(function (h) { return String(h.name).toLowerCase() === 'cookie'; });
        log('sendHeaders', d.url, cookie);
      },
      { urls: ['https://core.sih.app/*'] },
      ['requestHeaders']
    );
    log('webRequest hooked');
  } catch (e) { log('webRequest hook failed', String(e)); }
})();
