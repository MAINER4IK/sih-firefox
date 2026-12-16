import fs from 'node:fs';

const files = [
  'firefox-ext/js/angular/main.js',
  'firefox-ext/js/siteExt/global.bundle.js',
  'firefox-ext/js/sih_global.js',
  'firefox-ext/js/sih_global_header.js',
  'firefox-ext/js/SteamInventoryHelper.js'
];

for (const f of files) {
  if (!fs.existsSync(f)) { console.log('missing', f); continue; }
  const text = fs.readFileSync(f, 'utf8');
  console.log('===', f, 'len', text.length);
  let i = -1, n = 0;
  while ((i = text.indexOf('fetch(', i + 1)) >= 0 && n < 25) {
    n++;
    console.log('  ...', JSON.stringify(text.slice(Math.max(0, i - 150), i + 180).replace(/\s+/g, ' ')));
  }
  if (!n) console.log('  no fetch(');
}
