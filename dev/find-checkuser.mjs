import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/dist/assets/popup.c4644925.js', 'utf8');
for (const pat of ['BACKGROUND_CHECK_USER', 'storage.local.set({userInfo', 'storage.local.set({ userInfo', 'CHECK_USER']) {
  let i = -1, n = 0;
  console.log('===', pat);
  while ((i = t.indexOf(pat, i + 1)) >= 0 && n < 5) {
    n++;
    console.log('  ', JSON.stringify(t.slice(Math.max(0, i - 300), i + 300).replace(/\s+/g, ' ')));
  }
  if (!n) console.log('   none');
}
