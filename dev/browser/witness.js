// Observe the pinned bootstrap's sole namespace Proxy. Restore the constructor
// before any author code and forward the exact value of every property read.
// No property or extra domain appears on the namespace.
(report => {
    // Without a bootstrap there is no Proxy. Also catch author entry before
    // installation. The prelude itself reads this property as a classic script.
    Object.defineProperty(window, 'napplet', {
        configurable: true,
        get() {
            if (!document.currentScript) report('before-bootstrap');
            return undefined;
        }
    });
    const original = Proxy;
    window.Proxy = new original(original, {
        construct(target, [namespace, handler]) {
            window.Proxy = original;
            if (handler.get || Reflect.ownKeys(namespace).length) throw Error('unexpected namespace');
            handler.get = (object, key, receiver) => {
                const value = Reflect.get(object, key, receiver);
                const caller = new Error().stack.split('\n').at(-1);
                report(key === 'storage' && value === undefined ? caller : 'unexpected-read');
                return value;
            };
            return new original(namespace, handler);
        }
    });
})
