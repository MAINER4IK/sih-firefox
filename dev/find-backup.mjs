import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/bundle/js/background.js', 'utf8');
let i = -1, n = 0;
while ((i = t.indexOf('makeBackUp', i + 1)) >= 0 && n < 4) {
  n++;
  console.log('=== occurrence', n, 'idx', i);
  console.log(t.slice(Math.max(0, i - 1800), i + 900).replace(/\s+/g, ' '));
  console.log();
}
