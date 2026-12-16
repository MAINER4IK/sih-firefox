import fs from 'node:fs';

const probe = '<script src="/firefox/debug-probe-page.js"></script>';

const index = 'firefox-ext-debug/dist/index.html';
let html = fs.readFileSync(index, 'utf8');
if (!html.includes('debug-probe-page.js')) {
  html = html.replace('<head>', '<head>' + probe);
  fs.writeFileSync(index, html);
  console.log('index.html patched');
} else {
  console.log('index.html already patched');
}

const popup = 'firefox-ext-debug/html/tradeoffers.html';
let p = fs.readFileSync(popup, 'utf8');
if (!p.includes('debug-probe-page.js')) {
  p = p.replace('<meta charset="UTF-8" />', '<meta charset="UTF-8" />\n    ' + probe);
  fs.writeFileSync(popup, p);
  console.log('tradeoffers.html patched');
} else {
  console.log('tradeoffers.html already patched');
}
