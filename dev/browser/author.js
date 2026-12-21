// Returned to the extension only. No script in the parsed input can start
// the module. The parent consumes this closure once, after bind and load.
(function stage() {
    const check = installation();
    return () => {
        const verdict = check();
        if (verdict !== 'ready') return verdict;
        if (document.readyState !== 'complete') return 'early';
        for (const read of [() => localStorage, () => sessionStorage, () => document.cookie]) {
            try {
                read();
                return 'storage-accessible';
            } catch (error) {
                if (error.name !== 'SecurityError') return 'unknown-storage';
            }
        }
        const script = document.createElement('script');
        script.type = __TYPE__;
        script.textContent = __MODULE__;
        document.head.append(script);
        return 'released';
    };
})();
