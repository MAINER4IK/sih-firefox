(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const out = { tabs: {}, sda: {}, errors: [] };

  window.__errs = window.__errs || [];
  if (!window.__errHooked) {
    window.addEventListener('error', (e) => window.__errs.push('onerror: ' + e.message));
    window.addEventListener('unhandledrejection', (e) => window.__errs.push('unhandled: ' + String((e.reason && e.reason.message) || e.reason)));
    window.__errHooked = true;
  }

  const dismiss = () => {
    let n = 0;
    for (const label of ['Maybe later', 'Get Started', 'Done', 'Close', 'Choose later']) {
      const b = [...document.querySelectorAll('button')].find((e) => (e.innerText || '').trim() === label && e.offsetParent !== null);
      if (b) { b.click(); n++; }
    }
    return n;
  };
  const tab = (name) =>
    [...document.querySelectorAll('div')].find((e) => (e.innerText || '').trim() === name && String(e.className).includes('cursor-pointer'));

  dismiss();
  await sleep(300);
  dismiss();
  await sleep(300);

  // ---- tabs that talk to Steam pages / market
  for (const name of ['TRADES', 'FAVORITES', 'MARKET']) {
    const t = tab(name);
    if (!t) { out.tabs[name] = 'tab missing'; continue; }
    t.click();
    await sleep(2500);
    const text = document.body.innerText.replace(/\n+/g, ' | ');
    out.tabs[name] = {
      len: text.length,
      head: text.slice(0, 220),
      loading: /Checking authorization|Loading/i.test(text) ? 'maybe-loading' : 'ok'
    };
  }

  // ---- SDA
  tab('SDA').click();
  await sleep(2500);
  const sdaText = () => document.body.innerText.replace(/\n+/g, ' | ');
  out.sda.initial = sdaText().slice(0, 400);

  const codeOf = () => {
    const el = [...document.querySelectorAll('div,span')].find((e) => /^[0-9A-Z]{5}$/.test((e.innerText || '').trim()) && String(e.className).includes('guard-code'));
    if (el) return el.innerText.trim();
    const m = document.body.innerText.match(/\b[0-9A-Z]{5}\b/);
    return m ? m[0] : null;
  };
  const code1 = codeOf();

  // account row details
  const rows = [...document.querySelectorAll('.account-line')].map((r) => (r.innerText || '').replace(/\n+/g, ' ').trim());
  out.sda.accounts = rows;

  // toggles present on the SDA panel
  out.sda.toggles = [...document.querySelectorAll('input[type=checkbox]')].length;
  out.sda.googleSyncVisible = /Google Sync/.test(document.body.innerText);

  // confirmations tab
  const confBtn = [...document.querySelectorAll('button')].find((b) => (b.innerText || '').trim() === 'Confirmations');
  if (confBtn) { confBtn.click(); await sleep(2000); out.sda.confirmations = sdaText().slice(0, 260); }
  const histBtn = [...document.querySelectorAll('button')].find((b) => (b.innerText || '').trim() === 'History');
  if (histBtn) { histBtn.click(); await sleep(2000); out.sda.history = sdaText().slice(0, 260); }

  // copy button feedback
  const copyBtn = [...document.querySelectorAll('button')].find((b) => (b.innerText || '').trim() === 'Copy');
  if (copyBtn) { copyBtn.click(); await sleep(400); out.sda.copyFeedback = /Copied|Скопировано/i.test(document.body.innerText) ? 'shown' : 'none'; }

  // code rotation (TOTP period is 30s)
  await sleep(31000);
  const code2 = codeOf();
  out.sda.code1 = code1;
  out.sda.code2 = code2;
  out.sda.codeRotates = !!code1 && !!code2 && code1 !== code2;

  out.errors = window.__errs;
  return JSON.stringify(out, null, 1);
})()
