import fs from 'node:fs';
import path from 'node:path';

const root = 'firefox-ext';

function walk(dir, out = []) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) walk(p, out);
    else if (e.name.endsWith('.js')) out.push(p);
  }
  return out;
}

let hits = 0;
for (const file of walk(root)) {
  const text = fs.readFileSync(file, 'utf8');
  let i = -1;
  while ((i = text.indexOf('/my/', i + 1)) >= 0 && hits < 30) {
    hits++;
    console.log(file.replace(/\\/g, '/'), '|', JSON.stringify(text.slice(Math.max(0, i - 100), i + 100).replace(/\s+/g, ' ')));
  }
}
console.log('hits:', hits);
