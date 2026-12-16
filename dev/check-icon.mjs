import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/js/angular/main.js', 'utf8');
const pat = 'const n=e.replace(/\\.svg$/,"")';
let n = 0;
let i = -1;
while ((i = t.indexOf(pat, i + 1)) >= 0) n++;
console.log('occurrences:', n);
const at = t.indexOf(pat);
if (at >= 0) console.log(JSON.stringify(t.slice(at - 80, at + 160)));
