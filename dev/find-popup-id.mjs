import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/dist/assets/popup.c4644925.js', 'utf8');
let i = -1, n = 0;
while ((i = t.indexOf('chrome.runtime.id', i + 1)) >= 0 && n < 40) {
  n++;
  console.log('---', n);
  console.log(JSON.stringify(t.slice(Math.max(0, i - 120), i + 160)));
}
console.log('total shown', n);
