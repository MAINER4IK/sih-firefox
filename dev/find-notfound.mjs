import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/bundle/js/background.js', 'utf8');
const needle = 'Not found profile';
let i = t.indexOf(needle);
while (i >= 0) {
  console.log('--- idx', i);
  console.log(t.slice(Math.max(0, i - 700), i + 400).replace(/\s+/g, ' '));
  i = t.indexOf(needle, i + 1);
}
