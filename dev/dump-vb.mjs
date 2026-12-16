import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/bundle/js/background.js', 'utf8');
const i = t.indexOf('VB=(0,Te.Ch)(function');
console.log('VB at', i);
const seg = t.slice(i, i + 9000);
console.log(seg);
