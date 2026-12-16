import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/dist/assets/popup.c4644925.js', 'utf8');
const i = t.indexOf('checkAuthorization', 1000000);
const chunk = t.slice(Math.max(0, i - 5200), i - 1500);
console.log(chunk);
