import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/dist/assets/popup.c4644925.js', 'utf8');
const p = 'text:n("sda.status_messages.import_failed")';
let n = 0;
let i = -1;
while ((i = t.indexOf(p, i + 1)) >= 0) n++;
console.log('occurrences:', n);
const at = t.indexOf(p);
console.log(JSON.stringify(t.slice(Math.max(0, at - 200), at + 120)));
