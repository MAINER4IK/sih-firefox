(() => {
  const els = [...document.querySelectorAll('[class*=sih]')];
  const names = [...new Set(els.map((e) => String(e.className).split(' ')[0]))];
  return JSON.stringify({
    sih: els.length,
    classes: names.slice(0, 8),
    jquery: typeof window.jQuery,
    dollarJ: typeof window.$J,
    dollarJ2: typeof window.$J,
    sihid: typeof window.SIHID,
    sihLang: typeof window.SIHLang
  });
})()
