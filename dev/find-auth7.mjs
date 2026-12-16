import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/dist/assets/popup.c4644925.js', 'utf8');
const i = t.indexOf('checkAuthorization', 1000000);
console.log(t.slice(Math.max(0, i - 2500), i - 1200));
