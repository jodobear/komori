// Fixed experiment. The extension installs this listener in the new window.
// No author script remains in the parsed input. No native calls are exposed.
// Compare function identity as well as descriptor flags. A failed install
// may leave a read-only original in place. Capture before Kehto runs.
(function install() {
    const descriptor = Object.getOwnPropertyDescriptor;
    function watch(proto, key, field = 'value') {
        const original = descriptor(proto, key)?.[field];
        return () => {
            const d = descriptor(proto, key);
            return typeof d?.[field] === 'function' && d[field] !== original &&
                !d.configurable && !d.writable;
        };
    }
    const frame = [
        watch(Document.prototype, 'createElement'),
        watch(Document.prototype, 'createElementNS'),
        watch(DOMImplementation.prototype, 'createDocument'),
        watch(DOMParser.prototype, 'parseFromString'),
    ];
    const hints = [
        watch(HTMLLinkElement.prototype, 'rel', 'set'),
        watch(HTMLLinkElement.prototype, 'relList', 'get'),
        ...['add', 'toggle', 'replace'].map(key => watch(DOMTokenList.prototype, key)),
        watch(DOMTokenList.prototype, 'value', 'set'),
        ...['setAttribute', 'setAttributeNS', 'setAttributeNode', 'setAttributeNodeNS']
            .map(key => watch(Element.prototype, key)),
        ...['setNamedItem', 'setNamedItemNS'].map(key => watch(NamedNodeMap.prototype, key)),
        watch(Attr.prototype, 'value', 'set'),
        watch(Node.prototype, 'nodeValue', 'set'),
        watch(Node.prototype, 'textContent', 'set'),
    ];
    const policy = [watch(trustedTypes, 'createPolicy'), watch(Object.getPrototypeOf(trustedTypes), 'createPolicy')];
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
        if (!policy.every(installed => installed())) return refuse('no-policy');
        if (!frame[0]()) return refuse('no-frame-lock');
        if (!frame.every(installed => installed())) return refuse('incomplete-frame-lock');
        const xslt = descriptor(window, 'XSLTProcessor');
        if (window.XSLTProcessor !== undefined || !xslt || xslt.configurable || xslt.writable) {
            return refuse('unexpected-environment');
        }
        if (!hints.every(installed => installed())) return refuse('no-hint-lock');

        // Wrap the exact module body with entry and completion witnesses. An
        // exception in the module keeps the completion witness from running.
        const script = document.createElement('script');
        script.type = 'module';
        script.textContent = "dispatchEvent(new Event('KOODU_TEST-first-1'));\n" + __MODULE__ + `
            parent.postMessage('KOODU_FIRST', '*');
            parent.postMessage({generation: 1, verdict: 'completed'}, '*');
        `;
        mark('armed');
        document.head.append(script);
    }, {once: true});
})();
