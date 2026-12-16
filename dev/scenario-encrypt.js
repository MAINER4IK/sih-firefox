(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const inputs = [...document.querySelectorAll('input')];
  const setVal = (el, v) => {
    el.focus();
    el.value = v;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  };
  const pass = inputs.filter((i) => i.type === 'password');
  if (pass.length < 2) return 'expected 2 password inputs, got ' + pass.length + ' / ' + inputs.map((i) => i.type).join(',');
  setVal(pass[0], 'test-pass-1234');
  setVal(pass[1], 'test-pass-1234');
  await sleep(400);
  const btn = [...document.querySelectorAll('button')].find((e) => e.innerText.trim() === 'Set' && !e.disabled);
  if (!btn) return 'Set button disabled';
  btn.click();
  await sleep(4000);
  return JSON.stringify({ text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 500) });
})()
