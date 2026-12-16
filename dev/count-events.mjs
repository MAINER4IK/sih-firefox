// Count cross-world CustomEvent dispatches in the Chrome source tree.
import fs from 'node:fs';
import path from 'node:path';

const walk = (dir, acc = []) => {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) walk(p, acc);
    else if (p.endsWith('.js')) acc.push(p);
  }
  return acc;
};

let total = 0;
const per = {};
for (const file of walk(process.argv[2] || 'chrome-src')) {
  const text = fs.readFileSync(file, 'utf8');
  const m = text.match(/CustomEvent\((['"])set-actual-code\1/g);
  if (m) {
    per[file.replace(/\\/g, '/')] = m.length;
    total += m.length;
  }
}
console.log('total', total);
for (const [file, n] of Object.entries(per)) console.log(n, file);
