(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const log = [];
  const push = (m) => log.push(m);
  const byText = (text, sel = 'button,div') =>
    [...document.querySelectorAll(sel)].find((e) => (e.innerText || '').trim() === text);

  // devtools stand-in: record console output of the page
  window.__devlog = window.__devlog || [];
  if (!window.__hooked) {
    const orig = {};
    for (const k of ['log', 'warn', 'error', 'info', 'debug']) {
      orig[k] = console[k].bind(console);
      console[k] = (...a) => {
        window.__devlog.push({ k, a: a.map((x) => { try { return typeof x === 'string' ? x : JSON.stringify(x); } catch { return String(x); } }) });
        orig[k](...a);
      };
    }
    window.addEventListener('error', (e) => window.__devlog.push({ k: 'onerror', a: [e.message, e.filename + ':' + e.lineno] }));
    window.addEventListener('unhandledrejection', (e) => window.__devlog.push({ k: 'unhandledrejection', a: [String((e.reason && e.reason.stack) || e.reason)] }));
    window.__hooked = true;
  }

  // 1. SDA tab
  const sdaTab = [...document.querySelectorAll('div')].find((e) => (e.innerText || '').trim() === 'SDA' && String(e.className).includes('cursor-pointer'));
  sdaTab.click();
  await sleep(800);
  push('sda tab: ' + document.body.innerText.replace(/\n+/g, ' | ').slice(0, 200));

  // 2. Add an account -> Import Existing
  byText('Add an account').click();
  await sleep(500);
  byText('Import Existing').click();
  await sleep(800);

  // 3. hand a maFile to the file input, like a user picking a file
  const steamid = '76561190000000003';
  const secret = 'MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMg==';
  const mafile = {
    shared_secret: secret,
    serial_number: 4242,
    revocations: {},
    uri: 'https://steamcommunity.com/login/home',
    server_time: Math.floor(Date.now() / 1000),
    account_name: 'fxtest',
    token_gid: secret,
    identity_secret: secret,
    secret_1: secret,
    status: 1,
    device_id: 'android:0011223344556677',
    phone_number_hint: ''
  };
  const file = new File([JSON.stringify(mafile)], steamid + '.maFile', { type: 'application/json' });
  const input = document.querySelector('input[type=file]');
  const dt = new DataTransfer();
  dt.items.add(file);
  input.files = dt.files;
  input.dispatchEvent(new Event('change', { bubbles: true }));
  await sleep(800);
  push('after file: ' + document.body.innerText.replace(/\n+/g, ' | ').slice(-160));

  // 4. Next -> Confirm
  const next = byText('Next');
  if (!next) return JSON.stringify({ log, step: 'no Next button' });
  if (next.disabled) return JSON.stringify({ log, step: 'Next disabled' });
  next.click();
  await sleep(800);
  const confirm = byText('Confirm');
  if (!confirm) return JSON.stringify({ log, step: 'no Confirm button' });
  if (confirm.disabled) return JSON.stringify({ log, step: 'Confirm disabled' });
  confirm.click();
  await sleep(6000);

  return JSON.stringify({
    log,
    devlog: window.__devlog,
    finalText: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 500)
  });
})()
