(() => {
  window.__preloadRan = true;
  window.__ports = [];
  try {
    const orig = chrome.runtime.connect.bind(chrome.runtime);
    chrome.runtime.connect = function (...args) {
      const p = orig(...args);
      const rec = { name: (args[0] && args[0].name) || '', msgs: [], recv: [] };
      window.__ports.push(rec);
      const om = p.postMessage;
      p.postMessage = function (m) { rec.msgs.push(m); return om.apply(p, arguments); };
      try {
        p.onMessage.addListener((m) => rec.recv.push(m));
      } catch (e) {}
      return p;
    };
  } catch (e) {
    window.__preloadErr = String(e);
  }
})()
