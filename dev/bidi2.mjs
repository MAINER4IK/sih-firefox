// Thin CLI over dev/bidi-daemon.mjs
//   node bidi2.mjs tree
//   node bidi2.mjs eval <contextId> <expression>
//   node bidi2.mjs evalurl <urlSubstring> <expression>
//   node bidi2.mjs raw <method> <jsonParams>
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const DIR = process.env.BIDI_DIR || path.dirname(fileURLToPath(import.meta.url));
const CMD = path.join(DIR, 'bidi-cmd.jsonl');
const OUT = path.join(DIR, 'bidi-out');

function call(method, params = {}) {
  const id = `${Date.now()}-${Math.floor(Math.random() * 1e6)}`;
  fs.appendFileSync(CMD, JSON.stringify({ id, method, params }) + '\n');
  const file = path.join(OUT, `${id}.json`);
  const deadline = Date.now() + 180000;
  return new Promise((resolve, reject) => {
    const tick = () => {
      if (fs.existsSync(file)) {
        const data = JSON.parse(fs.readFileSync(file, 'utf8'));
        fs.unlinkSync(file);
        if (data.ok) resolve(data.result);
        else reject(new Error(data.error));
        return;
      }
      if (Date.now() > deadline) return reject(new Error('timeout waiting for daemon'));
      setTimeout(tick, 60);
    };
    tick();
  });
}

async function contexts() {
  const r = await call('browsingContext.getTree', {});
  const flat = [];
  const walk = (list) => list.forEach(c => { flat.push(c); if (c.children) walk(c.children); });
  walk(r.contexts);
  return flat;
}

async function main() {
  const [cmd, ...args] = process.argv.slice(2);
  if (cmd === 'tree') {
    for (const c of await contexts()) console.log(`${c.context}  ${c.url}`);
  } else if (cmd === 'eval') {
    const r = await call('script.evaluate', {
      expression: args[1],
      target: { context: args[0] },
      awaitPromise: true,
      resultOwnership: 'none',
      userActivation: true,
    });
    console.log(r.type === 'exception' ? 'EXCEPTION: ' + JSON.stringify(r.exceptionDetails, null, 2) : JSON.stringify(r.result, null, 2));
  } else if (cmd === 'evalurl') {
    const all = await contexts();
    const hit = all.find(c => c.url.includes(args[0]));
    if (!hit) throw new Error('no context matching ' + args[0] + '\n' + all.map(c => c.url).join('\n'));
    const r = await call('script.evaluate', {
      expression: args[1],
      target: { context: hit.context },
      awaitPromise: true,
      resultOwnership: 'none',
      userActivation: true,
    });
    console.log(r.type === 'exception' ? 'EXCEPTION: ' + JSON.stringify(r.exceptionDetails, null, 2) : JSON.stringify(r.result, null, 2));
  } else if (cmd === 'evalfile') {
    const js = fs.readFileSync(args[1], 'utf8');
    const r = await call('script.evaluate', {
      expression: js,
      target: { context: args[0] },
      awaitPromise: true,
      resultOwnership: 'none',
      userActivation: true,
    });
    console.log(r.type === 'exception' ? 'EXCEPTION: ' + JSON.stringify(r.exceptionDetails, null, 2) : JSON.stringify(r.result, null, 2));
  } else if (cmd === 'evalfileurl') {
    const all = await contexts();
    const hit = all.find(c => c.url.includes(args[0]));
    if (!hit) throw new Error('no context matching ' + args[0]);
    const js = fs.readFileSync(args[1], 'utf8');
    const r = await call('script.evaluate', {
      expression: js,
      target: { context: hit.context },
      awaitPromise: true,
      resultOwnership: 'none',
      userActivation: true,
    });
    console.log(r.type === 'exception' ? 'EXCEPTION: ' + JSON.stringify(r.exceptionDetails, null, 2) : JSON.stringify(r.result, null, 2));
  } else if (cmd === 'preload') {
    const fn = fs.readFileSync(args[0], 'utf8');
    const params = { functionDeclaration: fn };
    if (args[1] && args[1] !== 'all') params.contexts = [args[1]];
    console.log(JSON.stringify(await call('script.addPreloadScript', params)));
  } else if (cmd === 'shot') {
    const all = await contexts();
    const hit = args[0] === 'all' ? null : all.find((c) => c.url.includes(args[0]));
    const r = await call('browsingContext.captureScreenshot', hit ? { context: hit.context } : {});
    const file = args[1] || 'dev/shot.png';
    fs.writeFileSync(file, Buffer.from(r.data, 'base64'));
    console.log('saved ' + file);
  } else if (cmd === 'nav') {
    const r = await call('browsingContext.navigate', { context: args[0], url: args[1], wait: 'complete' });
    console.log(JSON.stringify(r));
  } else if (cmd === 'reload') {
    const r = await call('browsingContext.reload', { context: args[0], wait: 'complete' });
    console.log(JSON.stringify(r));
  } else if (cmd === 'sub') {
    const contexts = args.length ? args : undefined;
    const r = await call('session.subscribe', { events: ['log.entryAdded'], ...(contexts ? { contexts } : {}) });
    console.log(JSON.stringify(r));
  } else if (cmd === 'raw') {
    console.log(JSON.stringify(await call(args[0], args[1] ? JSON.parse(args[1]) : {}), null, 2));
  } else {
    console.log('unknown command');
  }
}

main().catch((e) => { console.error('ERROR: ' + e.message); process.exit(1); });
