(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const out = { steps: [], errors: [] };
  window.__errs = window.__errs || [];
  if (!window.__errHooked) {
    window.addEventListener('error', (e) => window.__errs.push('onerror: ' + e.message));
    window.addEventListener('unhandledrejection', (e) => window.__errs.push('unhandled: ' + String((e.reason && e.reason.message) || e.reason)));
    window.__errHooked = true;
  }
  const setVal = (el, v) => {
    el.focus(); el.value = v;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  };
  const byText = (t) => [...document.querySelectorAll('button,div')].find((e) => (e.innerText || '').trim() === t);

  // dismiss promos
  for (const label of ['Maybe later', 'Get Started', 'Done', 'Close']) {
    const b = byText(label);
    if (b && b.offsetParent !== null) { b.click(); await sleep(300); }
  }

  const sdaTab = [...document.querySelectorAll('div')].find((e) => (e.innerText || '').trim() === 'SDA' && String(e.className).includes('cursor-pointer'));
  sdaTab.click();
  await sleep(1500);

  if (document.body.innerText.includes('Enter encryption key')) {
    const pk = [...document.querySelectorAll('input')].find((i) => i.type === 'password') || document.querySelector('input');
    setVal(pk, 'test-pass-1234');
    await sleep(200);
    const c = byText('Confirm');
    c.click();
    await sleep(4000);
    out.steps.push('unlocked: ' + (document.body.innerText.includes('Enter encryption key') ? 'NO' : 'yes'));
  }

  const codeOf = () => {
    const el = [...document.querySelectorAll('div,span')].find((e) => /^[0-9A-Z]{5}$/.test((e.innerText || '').trim()) && String(e.className).includes('guard-code'));
    if (el) return el.innerText.trim();
    const m = document.body.innerText.match(/\b[0-9A-Z]{5}\b/);
    return m ? m[0] : null;
  };

  out.accounts = [...document.querySelectorAll('.account-line')].map((r) => (r.innerText || '').replace(/\n+/g, ' ').trim());
  out.code1 = codeOf();

  // confirmations / history views
  for (const label of ['Confirmations', 'History']) {
    const b = [...document.querySelectorAll('button')].find((x) => (x.innerText || '').trim() === label);
    if (!b) { out.steps.push(label + ': missing'); continue; }
    b.click();
    await sleep(2000);
    out.steps.push(label + ': ' + document.body.innerText.replace(/\n+/g, ' | ').slice(-140));
  }

  // template code rotation
  await sleep(31000);
  out.code2 = codeOf();
  out.rotates = !!out.code1 && !!out.code2 && out.code1 !== out.code2;

  out.errors = window.__errs;
  return JSON.stringify(out, null, 1);
})()
