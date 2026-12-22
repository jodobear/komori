// Only the frozen first-script fixture. No arbitrary file or service inputs.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { loadPreparation } from '../kehto/source.mjs';

const [, , name] = process.argv;
const prepare = await loadPreparation(process.env.KEHTO_WEB);
const raw = readFileSync(new URL('../admission/index.html', import.meta.url), 'utf8');
const author = "document.title='KOODU_FIRST';parent.postMessage('KOODU_FIRST','*')";
assert.equal(raw.trim(), '<!doctype html><title>Probe</title><script>' + author + '</script>');

// This lab never leaves a parser-executable author script after the prelude.
// Release the single known script only after this realm passes its checks.
function start(generation, control, mode, source) {
  const mark = label => dispatchEvent(new Event('KOMORI_TEST-' + label + '-' + generation));
  const report = verdict => parent.postMessage({ generation, verdict }, '*');
  const pinned = key => {
    const desc = Object.getOwnPropertyDescriptor(Document.prototype, key);
    return typeof desc?.value === 'function' && !desc.writable && !desc.configurable;
  };
  const csp = document.head.firstElementChild;
  const refuse = reason => {
    mark('failed');
    report(reason);
  };
  if (!window.napplet) return refuse('namespace-missing');
  if (Reflect.ownKeys(window.napplet).length || 'nostr' in window
      || 'RTCPeerConnection' in window || csp.httpEquiv !== 'Content-Security-Policy'
      || !csp.content.includes("connect-src 'none'")) return refuse('unexpected-environment');
  if (!control && (!window.trustedTypes?.defaultPolicy || !pinned('createElement')
      || !pinned('createElementNS') || !csp.content.includes("require-trusted-types-for 'script'"))) {
    return refuse('locks-missing');
  }
  mark(control ? 'control' : 'armed');
  const script = document.createElement('script');
  script.textContent = 'dispatchEvent(new Event("KOMORI_TEST-first-' + generation + '"));' + source;
  document.head.append(script);

  addEventListener('DOMContentLoaded', () => {
    if (mode === 'static') return report(window.length === 1 ? 'static-created' : 'missing');
    if (mode === 'transport') return report('ready');
    let operation;
    try {
      if (mode === 'markup') {
        const div = document.createElement('div');
        document.body.append(div);
        operation = 'innerHTML';
        div.innerHTML = '<iframe></iframe>';
      } else {
        operation = 'createElement';
        const frame = document.createElement('iframe');
        operation = undefined;
        if (mode === 'inline') frame.srcdoc = '<p>test</p>';
        document.body.append(frame);
        if (mode === 'transient') frame.remove();
      }
      report(mode + '-created');
    } catch (error) {
      if (!operation || !(error instanceof TypeError) ||
          error.message !== 'kehto: napplets may not create nested browsing contexts') throw error;
      report(mode + '-' + operation + '-refused');
    }
  }, { once: true });
}

function documentFor(mode, generation) {
  const control = name.startsWith('control-');
  const options = { domains: [] };
  if (control || mode === 'partial') {
    options.experimental = { nestedContextLock: false, resourceHintLock: false };
  }
  const original = mode === 'static' ? raw + '<iframe></iframe>' : raw;
  let prepared;
  try {
    prepared = mode === 'install-failure' ? original : prepare(original, options);
  } catch (error) {
    if (mode !== 'static' || !error.message.startsWith(
      'kehto: napplet markup declares a nested browsing context ')) throw error;
    return null;
  }
  const call = [generation, control, ['partial', 'install-failure'].includes(mode)
    ? 'transport' : mode, author].map(value => JSON.stringify(value)).join(',');
  const slot = '<script>' + author + '</script>';
  assert.equal(prepared.split(slot).length, 2);
  return prepared.replace(slot, () => '<script>(' + start + ')(' + call + ')</script>');
}

const mode = name.replace(/^(guard|control)-/, '');
const modes = mode === 'reload' ? ['transport', 'transport'] :
  mode === 'recover' ? ['partial', 'transport'] : [mode];
process.stdout.write(JSON.stringify(modes.map((m, i) => documentFor(m, i + 1))));
