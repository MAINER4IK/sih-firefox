import test from 'node:test';
import assert from 'node:assert';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { flush, loadScript, makeEvent } from './helpers.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const CLIENT = path.join(here, '..', 'firefox-assets', 'dnr-client.js');

function makePort() {
  return {
    name: '__SIH_FX_DNR_PORT__',
    sent: [],
    onMessage: makeEvent('port.onMessage'),
    onDisconnect: makeEvent('port.onDisconnect'),
    postMessage(message) { this.sent.push(message); },
    disconnect() { this.onDisconnect.fire(this); }
  };
}

function makeEnv(extra = {}) {
  const ports = [];
  const chrome = {
    runtime: {
      connect(info) {
        const port = makePort();
        port.name = info && info.name;
        ports.push(port);
        return port;
      }
    }
  };
  const sandbox = {
    chrome,
    self: null,
    console: { warn() {}, error() {}, log() {} },
    Promise
  };
  sandbox.self = sandbox;
  Object.assign(sandbox, extra);
  loadScript(CLIENT, sandbox);
  return { chrome, ports, sandbox };
}

test('client forwards calls over the port and resolves promises', async () => {
  const env = makeEnv();
  assert.equal(env.chrome.declarativeNetRequest.__sihFx.kind, 'proxy');
  const promise = env.chrome.declarativeNetRequest.updateDynamicRules({ addRules: [{ id: 1 }] });
  await flush(2);
  const port = env.ports[0];
  const request = port.sent[0];
  assert.equal(request.op, 'updateDynamicRules');
  assert.deepEqual(request.arg, { addRules: [{ id: 1 }] });
  port.onMessage.fire({ __sihDnrRes: true, rid: request.rid, ok: true, result: 'done' });
  assert.equal(await promise, 'done');
});

test('client errors reject the promise and reach the callback', async () => {
  const env = makeEnv();
  const api = env.chrome.declarativeNetRequest;

  const promise = api.getDynamicRules();
  await flush(2);
  let request = env.ports[0].sent[0];
  env.ports[0].onMessage.fire({ __sihDnrRes: true, rid: request.rid, ok: false, error: 'boom' });
  await assert.rejects(promise, /boom/);

  let callbackValue = 'not-called';
  api.getSessionRules((value) => { callbackValue = value; });
  await flush(2);
  request = env.ports[0].sent.at(-1);
  env.ports[0].onMessage.fire({ __sihDnrRes: true, rid: request.rid, ok: true, result: [{ id: 2 }] });
  await flush(2);
  assert.deepEqual(callbackValue, [{ id: 2 }]);
});

test('a closed port rejects in-flight calls and the next call reconnects', async () => {
  const env = makeEnv();
  const api = env.chrome.declarativeNetRequest;
  const first = api.getDynamicRules();
  await flush(2);
  assert.equal(env.ports.length, 1);
  env.ports[0].onDisconnect.fire(env.ports[0]);
  await assert.rejects(first, /port closed/);

  const second = api.getDynamicRules();
  await flush(2);
  assert.equal(env.ports.length, 2);
  const request = env.ports[1].sent[0];
  env.ports[1].onMessage.fire({ __sihDnrRes: true, rid: request.rid, ok: true, result: [] });
  assert.deepEqual(await second, []);
});

test('the client is not installed in the background page', () => {
  const env = makeEnv({ __SIH_FX_BACKGROUND__: true });
  assert.equal(env.chrome.declarativeNetRequest, undefined);
  assert.equal(env.ports.length, 0);
});
