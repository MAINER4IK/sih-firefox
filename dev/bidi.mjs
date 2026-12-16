// Minimal WebDriver BiDi client for the Firefox Nightly dev lab.
// Usage: node bidi.mjs <command> [args...]
//   node bidi.mjs tree
//   node bidi.mjs subscribe            -> writes events to bidi-events.jsonl
//   node bidi.mjs eval <contextId> <expression>
//   node bidi.mjs evalurl <urlSubstring> <expression>
import fs from 'node:fs';

const PORT = process.env.BIDI_PORT || 9333;
const WS = `ws://127.0.0.1:${PORT}/session`;
const EVENTS = process.env.BIDI_EVENTS || 'bidi-events.jsonl';

let nextId = 1;
const pending = new Map();

function connect() {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(WS);
    ws.onopen = () => resolve(ws);
    ws.onerror = (e) => reject(new Error('ws error: ' + (e.message || 'unknown')));
  });
}

function makeClient(ws) {
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.type === 'error') reject(new Error(`${msg.error}: ${msg.message}`));
      else resolve(msg.result);
    } else if (msg.type === 'event') {
      if (process.env.BIDI_LOG_EVENTS === '1') fs.appendFileSync(EVENTS, JSON.stringify(msg) + '\n');
    }
  };
}

function send(ws, method, params = {}) {
  const id = nextId++;
  const payload = { id, method, params };
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify(payload));
  });
}

async function main() {
  const [cmd, ...args] = process.argv.slice(2);
  const ws = await connect();
  makeClient(ws);

  // New session (built-in BiDi endpoint requires it once per connection).
  try {
    await send(ws, 'session.new', { capabilities: {} });
  } catch (e) {
    // Already started sessions are fine.
  }

  if (cmd === 'tree') {
    const r = await send(ws, 'browsingContext.getTree', {});
    for (const c of r.contexts) {
      console.log(`${c.context}  [${c.clientWindow ?? '-'}]  ${c.url}`);
    }
  } else if (cmd === 'subscribe') {
    await send(ws, 'session.subscribe', { events: ['log.entryAdded'] });
    console.log('subscribed; collecting to ' + EVENTS);
    // keep process alive and dump entries to stdout as well
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id && pending.has(msg.id)) {
        const { resolve, reject } = pending.get(msg.id);
        pending.delete(msg.id);
        if (msg.type === 'error') reject(new Error(`${msg.error}: ${msg.message}`));
        else resolve(msg.result);
      } else if (msg.type === 'event' && msg.method === 'log.entryAdded') {
        const e = msg.params;
        fs.appendFileSync(EVENTS, JSON.stringify(e) + '\n');
        const text = e.text ?? (e.args ? e.args.map(a => a.value ?? a.type).join(' ') : '');
        console.log(`[${e.level}] ${e.source?.context ?? ''} ${(e.source?.url || '').slice(-60)} :: ${text}`.slice(0, 500));
      }
    };
    await new Promise(() => {});
  } else if (cmd === 'raw') {
    const r = await send(ws, args[0], args[1] ? JSON.parse(args[1]) : {});
    console.log(JSON.stringify(r, null, 2));
  } else if (cmd === 'eval' || cmd === 'evalurl') {
    const target = cmd === 'eval' ? args[0] : await resolveContext(ws, args[0]);
    const expression = cmd === 'eval' ? args[1] : args[1];
    const r = await send(ws, 'script.evaluate', {
      expression,
      target: { context: target },
      awaitPromise: true,
      resultOwnership: 'none',
      userActivation: true,
    });
    console.log(JSON.stringify(r, null, 2));
  } else {
    console.log('unknown command');
  }
  ws.close();
  process.exit(0);
}

async function resolveContext(ws, urlSubstring) {
  const r = await send(ws, 'browsingContext.getTree', {});
  const flat = [];
  const walk = (list) => list.forEach(c => { flat.push(c); if (c.children) walk(c.children); });
  walk(r.contexts);
  const hit = flat.find(c => c.url.includes(urlSubstring));
  if (!hit) throw new Error('no context matching ' + urlSubstring + '\nhave: ' + flat.map(c => c.url).join('\n'));
  return hit.context;
}

main().catch((e) => { console.error('ERROR: ' + e.message); process.exit(1); });
