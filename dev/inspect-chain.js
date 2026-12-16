(() => {
  const btn = [...document.querySelectorAll('button')].find((b) => (b.innerText || '').trim() === 'I understand');
  if (!btn) return 'no I understand button';
  const chain = [];
  let el = btn;
  while (el && chain.length < 9) {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    chain.push({
      tag: el.tagName,
      cls: String(el.className).slice(0, 110),
      rect: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)],
      pos: cs.position, z: cs.zIndex, disp: cs.display, op: cs.opacity,
      txt: (el.innerText || '').replace(/\n+/g, ' | ').slice(0, 80)
    });
    el = el.parentElement;
  }
  const fixed = [...document.querySelectorAll('*')].filter((e) => getComputedStyle(e).position === 'fixed').slice(0, 10).map((e) => ({
    cls: String(e.className).slice(0, 80),
    rect: [Math.round(e.getBoundingClientRect().x), Math.round(e.getBoundingClientRect().y), Math.round(e.getBoundingClientRect().width), Math.round(e.getBoundingClientRect().height)],
    txt: (e.innerText || '').replace(/\n+/g, ' | ').slice(0, 60)
  }));
  return JSON.stringify({ chain, fixed }, null, 1);
})()
