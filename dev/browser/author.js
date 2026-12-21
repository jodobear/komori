// Returned to the extension only. No script in the parsed input can start
// the module. The parent consumes this closure once, after bind and load.
(function stage() {
    const check = installation();
    return () => {
        const verdict = check();
        if (verdict !== 'ready') return verdict;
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
        const script = document.createElement('script');
        script.type = __TYPE__;
        script.textContent = __MODULE__;
        document.head.append(script);
        return 'released';
    };
})();
