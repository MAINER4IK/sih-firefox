import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/dist/assets/popup.c4644925.js', 'utf8');
const i = t.indexOf('BACKGROUND_GET_SIH_APP_TOKEN');
console.log('idx', i);
console.log(t.slice(Math.max(0, i - 4200), i + 400));
