// Fixed experiment. The extension installs this listener in the new window.
// No author script remains in the parsed input. No native calls are exposed.
addEventListener('DOMContentLoaded', () => {
    if (location.href !== 'about:srcdoc' || parent !== top) return;
    const mark = name => dispatchEvent(new Event('KOODU_TEST-' + name + '-1'));
    const refuse = verdict => {
        mark('failed');
        parent.postMessage({generation: 1, verdict}, '*');
    };
    if (!window.napplet) return refuse('no-bootstrap');
    const meta = document.head.firstElementChild;
    if (document.scripts.length !== 1 || window.length || Reflect.ownKeys(window.napplet).length
        || 'nostr' in window || window.RTCPeerConnection !== undefined
        || meta.httpEquiv !== 'Content-Security-Policy' || !meta.content.includes("connect-src 'none'")
        || !meta.content.includes("require-trusted-types-for 'script'") || !window.trustedTypes?.defaultPolicy) {
        return refuse('unexpected-environment');
    }
    const descriptor = Object.getOwnPropertyDescriptor;
    function pinned(proto, key) {
        const d = descriptor(proto, key);
        return typeof d?.value === 'function' && !d.configurable && !d.writable;
    }
    if (!pinned(Document.prototype, 'createElement') || !pinned(Document.prototype, 'createElementNS')
        || !pinned(DOMImplementation.prototype, 'createDocument') || !pinned(DOMParser.prototype, 'parseFromString')
        || window.XSLTProcessor !== undefined || descriptor(window, 'XSLTProcessor')?.configurable !== false) {
        return refuse('no-frame-lock');
    }
    const rel = descriptor(HTMLLinkElement.prototype, 'rel');
    if (typeof rel?.set !== 'function' || rel.configurable) return refuse('no-hint-lock');

    // Only the signed fixture's module body plus a diagnostic epilogue. An
    // exception in the module keeps the completion witness from running.
    const script = document.createElement('script');
    script.type = 'module';
    script.textContent = __MODULE__ + `
        ;dispatchEvent(new Event('KOODU_TEST-first-1'));
        parent.postMessage('KOODU_FIRST', '*');
        parent.postMessage({generation: 1, verdict: 'completed'}, '*');
    `;
    mark('armed');
    document.head.append(script);
}, {once: true});
