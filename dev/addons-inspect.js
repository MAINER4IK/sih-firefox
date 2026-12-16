(() => {
  const found = [];
  const walk = (root, depth = 0) => {
    if (!root || depth > 8) return;
    const els = root.querySelectorAll ? root.querySelectorAll('*') : [];
    for (const el of els) {
      const text = (el.innerText || '').trim();
      if (el.tagName === 'BUTTON' || el.tagName === 'MOZ-BUTTON' || el.tagName === 'INPUT') {
        const label = (el.getAttribute('aria-label') || el.getAttribute('label') || text || '').trim();
        if (label) found.push({ tag: el.tagName, label: label.slice(0, 60), cls: String(el.className).slice(0, 60) });
      }
      if (el.shadowRoot) walk(el.shadowRoot, depth + 1);
    }
  };
  walk(document);
  const hasSih = document.documentElement.innerHTML.includes('Steam Inventory Helper');
  return JSON.stringify({ hasSih, buttons: found.slice(0, 40) });
})()
