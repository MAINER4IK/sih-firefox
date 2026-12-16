import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/bundle/js/background.js', 'utf8');
const pat = 'BACKGROUND_SDA_MULTI_IMPORT_ACCOUNTS';
let i = -1, n = 0;
while ((i = t.indexOf(pat, i + 1)) >= 0 && n < 6) {
  n++;
  console.log('=== occurrence', n, 'idx', i);
  console.log(t.slice(Math.max(0, i - 300), i + 1200).replace(/\s+/g, ' '));
}
