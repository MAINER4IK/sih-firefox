(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  window.__msgs = [];
  if (!window.__msgHooked) {
    const orig = chrome.runtime.sendMessage.bind(chrome.runtime);
    chrome.runtime.sendMessage = function (...args) {
      const cb = args[args.length - 1];
      let payload = '(unknown)';
      try { payload = JSON.stringify(args[args.length - 2]).slice(0, 200); } catch {}
      const t0 = Date.now();
      if (typeof cb === 'function') {
        const wrapped = (reply) => {
          window.__msgs.push({ payload, ms: Date.now() - t0, reply: reply === undefined ? 'undefined' : JSON.stringify(reply).slice(0, 400), err: (chrome.runtime.lastError && chrome.runtime.lastError.message) || null });
          return cb(reply);
        };
        args[args.length - 1] = wrapped;
      }
      return orig(...args);
    };
    window.__msgHooked = true;
  }

  const btn = [...document.querySelectorAll('button')].find((b) => (b.innerText || '').trim() === 'Sign In to enable Google Sync');
  if (!btn) return JSON.stringify({ step: 'no google button', text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 400) });
  btn.click();
  await sleep(6000);

  return JSON.stringify({ msgs: window.__msgs, text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 600) }, null, 1);
})()
