(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const byText = (text, sel = 'button,div') =>
    [...document.querySelectorAll(sel)].find((e) => (e.innerText || '').trim() === text);

  // promos and leftover dialogs sit on top of the panel, close them first
  for (let i = 0; i < 4; i++) {
    let closed = 0;
    for (const label of ['Maybe later', 'Get Started', 'Done', 'Close']) {
      const b = byText(label);
      if (b && b.offsetParent !== null) { b.click(); closed++; }
    }
    if (!closed) break;
    await sleep(400);
  }

  // record every message the popup sends, and its reply
  window.__msgs = window.__msgs || [];
  if (!window.__msgHooked) {
    const orig = chrome.runtime.sendMessage.bind(chrome.runtime);
    chrome.runtime.sendMessage = function (...args) {
      const cb = args[args.length - 1];
      let type = '(unknown)';
      try { type = JSON.stringify(args[args.length - 2]).slice(0, 120); } catch {}
      const t0 = Date.now();
      if (typeof cb === 'function') {
        const wrapped = (reply) => {
          window.__msgs.push({ type, ms: Date.now() - t0, reply: reply === undefined ? 'undefined' : JSON.stringify(reply).slice(0, 300), err: (chrome.runtime.lastError && chrome.runtime.lastError.message) || null });
          return cb(reply);
        };
        args[args.length - 1] = wrapped;
      }
      return orig(...args);
    };
    window.__msgHooked = true;
  }

  const sdaTab = [...document.querySelectorAll('div')].find((e) => (e.innerText || '').trim() === 'SDA' && String(e.className).includes('cursor-pointer'));
  sdaTab.click();
  await sleep(600);

  // the lab profile may be encrypted from a previous run
  if (document.body.innerText.includes('Enter encryption key')) {
    const setVal = (el, v) => {
      el.focus(); el.value = v;
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
    };
    const pk = [...document.querySelectorAll('input')].find((i) => i.type === 'password') || document.querySelector('input');
    setVal(pk, 'test-pass-1234');
    await sleep(200);
    const confirm = byText('Confirm');
    if (confirm && !confirm.disabled) confirm.click();
    await sleep(4000);
  }

  const addBtn = byText('Add an account');
  if (!addBtn) return JSON.stringify({ step: 'no Add an account', text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 300) });
  addBtn.click();
  await sleep(400);
  const importBtn = byText('Import Existing');
  if (!importBtn) return JSON.stringify({ step: 'no Import Existing', text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 300) });
  importBtn.click();
  await sleep(600);

  const steamid = '76561190000000006';
  const secret = 'MDEyMzQ1Njc4OTAxMjM0NTY3ODk=';
  const mafile = {
    shared_secret: secret, serial_number: 4242, revocations: {},
    uri: 'https://steamcommunity.com/login/home', server_time: Math.floor(Date.now() / 1000),
    account_name: 'fxtest3', token_gid: secret, identity_secret: secret, secret_1: secret,
    status: 1, device_id: 'android:0011223344556677', phone_number_hint: '',
    Session: { SteamID: steamid, SessionID: secret, WebCookie: 'test-cookie' }
  };
  const file = new File([JSON.stringify(mafile)], steamid + '.maFile', { type: 'application/json' });
  const input = document.querySelector('input[type=file]');
  const dt = new DataTransfer();
  dt.items.add(file);
  input.files = dt.files;
  input.dispatchEvent(new Event('change', { bubbles: true }));
  await sleep(800);

  byText('Next').click();
  await sleep(600);
  byText('Confirm').click();
  await sleep(5000);

  return JSON.stringify({ msgs: window.__msgs, finalText: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 400) }, null, 1);
})()
