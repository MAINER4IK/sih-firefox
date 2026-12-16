import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/dist/assets/popup.c4644925.js', 'utf8');
let i = -1, n = 0;
while ((i = t.indexOf('BACKGROUND_GET_SIH_APP_TOKEN', i + 1)) >= 0) {
  n++;
  console.log('=== occurrence', n, 'idx', i);
  if (i > 600000) {
    console.log(t.slice(Math.max(0, i - 3000), i + 200));
  }
}
console.log('total', n);
