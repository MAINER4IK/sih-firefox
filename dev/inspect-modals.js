(() => {
  const out = [];
  const nodes = [...document.querySelectorAll('div')].filter((d) => {
    const c = String(d.className || '');
    return /modal|overlay|backdrop/i.test(c);
  });
  for (const d of nodes.slice(0, 12)) {
    const r = d.getBoundingClientRect();
    const cs = getComputedStyle(d);
    out.push({
      cls: String(d.className).slice(0, 90),
      rect: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)],
      pos: cs.position, z: cs.zIndex, display: cs.display, vis: cs.visibility,
      text: (d.innerText || '').replace(/\n+/g, ' | ').slice(0, 120)
    });
  }
  return JSON.stringify(out, null, 1);
})()
