import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/dist/assets/popup.c4644925.js', 'utf8');
const i = t.indexOf('chrome.storage.onChanged.addListener');
console.log('onChanged at', i);
const start = Math.max(0, i - 6000);
console.log(t.slice(start, i));
