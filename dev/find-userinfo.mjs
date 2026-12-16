import fs from 'node:fs';

const files = [
  'firefox-ext/bundle/js/background.js',
  'firefox-ext/bundle/js/common.js',
  'firefox-ext/dist/assets/popup.c4644925.js'
];

for (const f of files) {
  const t = fs.readFileSync(f, 'utf8');
  console.log('===', f);
  for (const pat of ['set({userInfo', 'setLocal("userInfo"', 'set({ userInfo', 'userInfo:']) {
    let i = -1, n = 0;
    while ((i = t.indexOf(pat, i + 1)) >= 0 && n < 4) {
      n++;
      console.log('  ', JSON.stringify(pat), JSON.stringify(t.slice(Math.max(0, i - 260), i + 220).replace(/\s+/g, ' ')));
    }
  }
}
