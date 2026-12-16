import fs from 'node:fs';

const p = 'firefox-ext-debug/manifest.json';
const m = JSON.parse(fs.readFileSync(p, 'utf8'));

// background: probe first, then compat, then the promise-diagnostic helper
const scripts = m.background.scripts.filter(
  (s) => s !== 'firefox/debug-probe-pre.js' && s !== 'firefox/debug-probe.js'
);
const idx = scripts.indexOf('firefox/compat.js');
scripts.splice(idx + 1, 0, 'firefox/debug-probe-pre.js');
scripts.unshift('firefox/debug-probe.js');
m.background.scripts = scripts;

const steam = ['*://steamcommunity.com/*', '*://*.steampowered.com/*'];
m.content_scripts = m.content_scripts.filter(
  (g) => !(g.js || []).some((s) => s.startsWith('firefox/debug-probe-'))
);
m.content_scripts.push({ js: ['firefox/debug-probe-content.js'], matches: steam, run_at: 'document_idle', all_frames: false });
m.content_scripts.push({ js: ['firefox/debug-probe-main.js'], matches: steam, run_at: 'document_start', all_frames: false, world: 'MAIN' });

fs.writeFileSync(p, JSON.stringify(m, null, 2));
console.log('background:', m.background.scripts.join(', '));
console.log('content groups:', m.content_scripts.length);
