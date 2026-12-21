(function stage() {
    // Parser mode observes the existing module. Only staged mode inserts one.
    const parser = __PARSER__;
    const check = installation(parser ? 2 : 1);
    let blocked = false;
    addEventListener('DOMContentLoaded', () => {
        if (!document.querySelector('meta[http-equiv="Content-Security-Policy"]')) return;
        addEventListener('securitypolicyviolation', event => {
            blocked = event.isTrusted && event.effectiveDirective === 'connect-src';
        }, {once: true});
        fetch('http://127.0.0.1:38766/forbidden', {credentials: 'omit'}).catch(() => {});
    }, {once: true});
    return () => {
        const verdict = check();
        if (verdict !== 'ready') return verdict;
        if (!blocked) return 'checking-policy';
        if (document.readyState !== 'complete') return 'early';
        for (const name of ["localStorage", "sessionStorage"]) {
            try {
                window[name].setItem("fixture", "unexpected");
                return name + '-accessible';
            } catch (error) {
                if (error.name !== 'SecurityError') return 'unknown-storage';
            }
        }
        if (document.cookie !== '') return 'inherited-cookie';
        document.cookie = 'author=unexpected; Path=/';
        if (document.cookie !== '') return 'writable-cookie';
        try {
            document.createElement('iframe');
            return 'factory-unlocked';
        } catch (error) {
            if (!(error instanceof TypeError) ||
                error.message !== 'kehto: napplets may not create nested browsing contexts') {
                return 'unknown-factory';
            }
        }
        if (parser) return 'observed';
        const script = document.createElement('script');
        script.type = __TYPE__;
        script.textContent = __MODULE__;
        document.head.append(script);
        return 'released';
    };
})();
