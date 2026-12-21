// Observe the pinned bootstrap's sole namespace Proxy. Restore the constructor
// before any author code and forward the exact value of every property read.
// No property or extra domain appears on the namespace.
(report => {
    // Without a bootstrap there is no Proxy. Also catch author entry before
    // installation. The prelude itself reads this property as a classic script.
    const check = installation(2);
    for (const name of ['DOMContentLoaded', 'load']) {
        addEventListener(name, event => {
            if (event.isTrusted && event.target === document) report('phase ' + name);
        }, {once: true});
    }
    let probing = true;
    Object.defineProperty(window, 'napplet', {
        configurable: true,
        get() {
            if (probing) report('watch');
            else if (!document.currentScript) report('before-bootstrap');
            return undefined;
        }
    });
    void window.napplet;
    probing = false;
    const original = Proxy;
    const probe = Symbol();
    window.Proxy = new original(original, {
        construct(target, [namespace, handler]) {
            window.Proxy = original;
            if (handler.get || Reflect.ownKeys(namespace).length) throw Error('unexpected namespace');
            handler.get = (object, key, receiver) => {
                const value = Reflect.get(object, key, receiver);
                if (key === probe) {
                    report('namespace');
                    return value;
                }
                report('phase read ' + document.readyState + ' ' + check());
                const caller = new Error().stack.split('\n').at(-1);
                report(key === 'storage' && value === undefined ? caller : 'unexpected-read');
                return value;
            };
            const root = new original(namespace, handler);
            void root[probe];
            return root;
        }
    });
})
