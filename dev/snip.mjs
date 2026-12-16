// Print snippets around matches of a literal in a (minified) file.
// usage: node dev\snip.mjs <file> <literal> [before] [after] [max]
import fs from 'node:fs';

const [file, needle, before = 400, after = 1200, max = 3] = process.argv.slice(2);
const raw = fs.readFileSync(file, 'utf8');
let from = 0;
let n = 0;
while (n < Number(max)) {
  const i = raw.indexOf(needle, from);
  if (i < 0) break;
  const start = Math.max(0, i - Number(before));
  const end = Math.min(raw.length, i + Number(after));
  console.log(`\n=== match ${n + 1} @ ${i} ===`);
  console.log(raw.slice(start, end));
  from = i + needle.length;
  n++;
}
if (n === 0) console.log('no match');
