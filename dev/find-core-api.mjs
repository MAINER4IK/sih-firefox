import fs from 'node:fs';

for (const f of ['firefox-ext/bundle/js/background.js', 'firefox-ext/dist/assets/popup.c4644925.js']) {
  const t = fs.readFileSync(f, 'utf8');
  console.log('===', f);
  for (const pat of ['core.sih.app', '/get/token']) {
    let i = -1, n = 0;
    while ((i = t.indexOf(pat, i + 1)) >= 0 && n < 4) {
      n++;
      console.log(' ---', pat, i);
      console.log('   ', JSON.stringify(t.slice(Math.max(0, i - 320), i + 200).replace(/\s+/g, ' ')));
    }
  }
}
