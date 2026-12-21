// Fixed diagnostic peer. Keep the pinned prelude intact and use no author code.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { loadPreparation } from '../kehto/source.mjs';
import { transportSources } from '../kehto/transport.mjs';

const root = process.env.KEHTO_WEB;
const prepare = await loadPreparation(root);
const sources = transportSources(root);

// The private host imports only the same nine digest-checked modules as Node.
// Inline relative imports so the HTTP witness need never serve module paths.
function moduleURL(name) {
  const source = sources.get('kehto:/' + name + '.js');
  assert.ok(source, name);
  const body = source.replace(/^import (.*) from '\.\/([a-z-]+)\.js';$/gm,
    (_, bindings, dependency) => "import " + bindings + " from '" + moduleURL(dependency) + "';");
  return 'data:text/javascript;base64,' + Buffer.from(body).toString('base64');
}

function instrument(generation) {
  const Channel = window.MessageChannel;
  const replies = [];
  let port;
  // Capture only the bootstrap's endpoint. Never publish the port.
  window.MessageChannel = class extends Channel {
    constructor() {
      super();
      window.MessageChannel = Channel;
      port = this.port1;
      port.addEventListener('message', observe);
      port.start();
    }
  };
  const seen = [];
  let shell, pending;
  addEventListener('fixture-entry', () => {
    const mark = label => dispatchEvent(new Event('KOODU_TEST-' + label + '-' + generation));
    mark('armed');
    shell = window.napplet.shell;
    const names = Reflect.ownKeys(window.napplet);
    if ('nostr' in window || names.some(name => typeof name !== 'string')) throw Error('unexpected API');
    mark('first');
    // Delimit automatic traffic before calling any shell method.
    port.postMessage({ fixture: 'entry', names });
    if (shell) {
      shell.onReady(env => seen.push(env));
      pending = shell.ready();
    }
    let resolved = false;
    pending?.then(() => { resolved = true; });
    queueMicrotask(() => {
      if (resolved || seen.length) throw Error('early readiness');
      port.postMessage({ fixture: 'waiting' });
      if (!shell) port.postMessage({ type: 'shell.ready' });
      port.postMessage({ type: 'shell.ready' });
      port.postMessage({ fixture: 'drain' });
    });
  }, { once: true });

  async function observe(event) {
    if (event.ports.length) throw Error('unexpected transfer');
    if (event.data !== null) {
      replies.push(event.data);
      return;
    }
    event.stopImmediatePropagation();
    if (shell) {
      const env = await pending;
      shell.onReady(value => seen.push(value));
      if (seen.length !== 2 || seen.some(value => value !== env) || await shell.ready() !== env
          || ![env, env.capabilities, env.capabilities.domains, shell.services].every(Object.isFrozen)
          || !shell.supports('shell') || shell.supports('relay') || shell.services.length
          || JSON.stringify(env.capabilities.domains) !== '["shell"]') throw Error('bad environment');
    }
    port.postMessage({ fixture: 'done', replies, callbacks: seen.length });
  }
}

const raw = readFileSync(new URL('../admission/index.html', import.meta.url), 'utf8');
const slot = "<script>document.title='KOODU_FIRST';parent.postMessage('KOODU_FIRST','*')</script>";
const prelude = '<script data-kehto-nip5d-injection>';
const frames = [true, false, true].map((enabled, i) => {
  const html = prepare(raw, { domains: enabled ? ['shell'] : [] });
  assert.equal(html.split(slot).length, 2);
  assert.equal(html.split(prelude).length, 2);
  // The original fixture emits window telemetry. This peer uses only its port.
  return html.replace(prelude, () => '<script>(' + instrument + ')(' + (i + 1) + ')</script>' + prelude)
    .replace(slot, "<script>dispatchEvent(new Event('fixture-entry'))</script>");
});
process.stdout.write(JSON.stringify({
  frames, transport: moduleURL('nip5d-transport'), registry: moduleURL('origin-registry'),
  sessions: moduleURL('session-registry'), shell: moduleURL('shell-ready'),
}));
