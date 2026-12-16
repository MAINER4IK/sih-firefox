import fs from 'node:fs';

const f = 'firefox-ext/dist/assets/popup.c4644925.js';
const lines = fs.readFileSync(f, 'utf8').split(/\r?\n/);
console.log('lines:', lines.length, 'line334 len:', (lines[333] || '').length);
const l = lines[333] || '';
let i = -1, n = 0;
while ((i = l.indexOf('success', i + 1)) >= 0 && n < 12) {
  n++;
  console.log('---', i);
  console.log(JSON.stringify(l.slice(Math.max(0, i - 200), i + 120)));
}
