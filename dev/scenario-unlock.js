(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const setVal = (el, v) => {
    el.focus();
    el.value = v;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  };
  const pk = [...document.querySelectorAll('input')].find((i) => i.type === 'password') || document.querySelector('input');
  if (!pk) return 'no input';
  setVal(pk, 'test-pass-1234');
  await sleep(300);
  const btn = [...document.querySelectorAll('button')].find((e) => e.innerText.trim() === 'Confirm' && !e.disabled);
  if (!btn) return 'Confirm disabled';
  btn.click();
  await sleep(5000);
  return JSON.stringify({ text: document.body.innerText.replace(/\n+/g, ' | ').slice(0, 600) });
})()
