// Compare only Kehto's browser admission and generated namespace. No browser or SDK.
import assert from 'node:assert/strict';
import { preflight } from './preflight.mjs';
import { test } from 'node:test';
import { loadAdmission } from './source.mjs';

const admit = await loadAdmission(process.argv[2]);
const artifact = '<head><script>/* author marker */</script></head>';

for (const [name, options, expected] of [
  ['base', {}, 'committed'],
  ['optional absent', { optional: ['shell'] }, 'committed'],
  ['required absent', { required: ['shell'] }, 'denied'],
  ['offered even if undeclared', { available: ['shell'] }, 'committed'],
  ['required present', { required: ['shell'], available: ['shell'] }, 'committed'],
  ['missing frame policy', { policy: false }, 'invalid'],
  ['static child', { html: '<iframe></iframe>' }, 'invalid'],
  ['different principal', { hash: 'other' }, 'invalid'],
  ['replacement during decision', { replace: true }, 'cancelled'],
]) {
  test(name, { timeout: 2000 }, async () => {
    const { result, events, prepared, invalidate } = await preflight(admit, { html: artifact, ...options });
    assert.equal(result.status, expected);
    if (expected === 'committed') {
      assert.deepEqual(result.domains, options.available ?? []);
      assert.equal(result.mode, 'isolated');
      await checkNamespace(prepared, options.available ?? []);
      assert.deepEqual(events, ['register', 'admit', 'subscribe', 'commit']);
      invalidate();
      assert.equal(events.at(-1), 'remove', 'invalidation must retire immediately');
      result.retire();
      assert.deepEqual(events, ['register', 'admit', 'subscribe', 'commit',
        'unsubscribe', 'destroy', 'unregister', 'remove']);
    } else if (expected === 'cancelled') {
      assert.deepEqual(events, ['register', 'admit', 'subscribe', 'unsubscribe', 'destroy', 'unregister']);
    } else {
      assert.deepEqual(events, []);
      assert.deepEqual(result.deniedRequired, expected === 'denied' ? ['shell'] : []);
    }
  });
}

async function checkNamespace(srcdoc, domains) {
  assert.ok(srcdoc.startsWith('<head><meta http-equiv="Content-Security-Policy"'));
  const match = srcdoc.match(/<script data-kehto-nip5d-injection>([\s\S]*?)<\/script>/);
  assert.ok(match && match.index < srcdoc.indexOf('/* author marker */'));
  const listeners = new Set();
  const wire = [];
  const peer = {};
  const port = {
    start() { wire.push('start'); },
    addEventListener(type, fn) { assert.equal(type, 'message'); listeners.add(fn); },
    removeEventListener(type, fn) { listeners.delete(fn); },
    postMessage(message) {
      assert.ok(listeners.size > 0, 'receiver missing before ready');
      wire.push(message);
    },
  };
  const win = {
    document: { implementation: { createHTMLDocument: () => ({}) } },
    parent: { postMessage(message, target, ports) {
      assert.equal(ports.length, 1);
      assert.equal(ports[0], peer);
      wire.push(message);
    } },
    MessageChannel: class { port1 = port; port2 = peer; },
  };
  // Only generated, pinned bootstrap with fixed inputs. Never evaluate an artifact.
  new Function('window', match[1])(win);
  assert.deepEqual(Reflect.ownKeys(win.napplet), domains);
  const expected = ['start', { type: 'napplet.hello' }];
  if (domains.length) {
    expected.push({ type: 'shell.ready' });
    const shell = win.napplet.shell;
    assert.equal(shell.supports('shell'), true);
    assert.equal(shell.supports('relay'), false);
    assert.deepEqual(shell.services, []);
    const seen = [];
    shell.onReady(env => seen.push(env));
    const ready = shell.ready();
    let resolved = false;
    ready.then(() => { resolved = true; });
    const data = { type: 'shell.init', capabilities: { domains: ['shell'] }, services: ['one'] };
    function send(currentTarget, msg) {
      for (const fn of [...listeners]) fn({ currentTarget, data: msg });
    }
    send(peer, data);
    await Promise.resolve();
    assert.equal(resolved, false);
    assert.deepEqual(seen, []);
    send(port, data);
    send(port, { ...data, services: ['two'] });
    shell.onReady(env => seen.push(env));
    assert.equal(seen.length, 2);
    assert.equal(seen[0], seen[1]);
    assert.ok(Object.isFrozen(seen[0]) && Object.isFrozen(shell.services));
    assert.ok(Object.isFrozen(seen[0].capabilities));
    assert.ok(Object.isFrozen(seen[0].capabilities.domains));
    assert.deepEqual(shell.services, ['one']);
    assert.equal(await ready, seen[0]);
    assert.equal(await shell.ready(), seen[0]);
    assert.deepEqual(seen[0].capabilities.domains, ['shell']);
  }
  assert.deepEqual(wire, expected);
}
