import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/dist/assets/popup.c4644925.js', 'utf8');
let i = -1, n = 0;
while ((i = t.indexOf('checkAuthorization', i + 1)) >= 0 && n < 10) {
  n++;
  if (t.slice(Math.max(0, i - 40), i + 30).includes('=>{const{normalize')) continue; // i18n definition
  console.log('---', n, 'idx', i);
  console.log(JSON.stringify(t.slice(Math.max(0, i - 900), i + 500)));
}
