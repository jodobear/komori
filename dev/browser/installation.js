// Compare function identity as well as descriptor flags. A failed install
// may leave a read-only original in place. Capture before Kehto runs.
function installation(scripts = 1) {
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
    return () => {
        if (location.href !== 'about:srcdoc' || parent !== top) return 'wrong-window';
        if (!window.napplet) return 'no-bootstrap';
        const meta = document.head.firstElementChild;
        if (document.scripts.length !== scripts || window.length || Reflect.ownKeys(window.napplet).length
            || 'nostr' in window || window.RTCPeerConnection !== undefined
            || meta.httpEquiv !== 'Content-Security-Policy' || !meta.content.includes("connect-src 'none'")
            || !meta.content.includes("require-trusted-types-for 'script'") || !window.trustedTypes?.defaultPolicy) {
            return 'unexpected-environment';
        }
        if (!policy.every(installed => installed())) return 'no-policy';
        if (!frame[0]()) return 'no-frame-lock';
        if (!frame.every(installed => installed())) return 'incomplete-frame-lock';
        const xslt = descriptor(window, 'XSLTProcessor');
        if (window.XSLTProcessor !== undefined || !xslt || xslt.configurable || xslt.writable) {
            return 'unexpected-environment';
        }
        if (!hints.every(installed => installed())) return 'no-hint-lock';
        return 'ready';
    };
}
