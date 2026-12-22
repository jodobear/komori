(function install() {
    const check = installation();
    addEventListener('DOMContentLoaded', () => {
        if (location.href !== 'about:srcdoc' || parent !== top) return;
        const mark = name => dispatchEvent(new Event('KOMORI_TEST-' + name + '-1'));
        const refuse = verdict => {
            mark('failed');
            parent.postMessage({generation: 1, verdict}, '*');
        };
        const verdict = check();
        if (verdict !== 'ready') return refuse(verdict);

        // Wrap the exact module body with entry and completion witnesses. An
        // exception in the module keeps the completion witness from running.
        const script = document.createElement('script');
        script.type = 'module';
        script.textContent = "dispatchEvent(new Event('KOMORI_TEST-first-1'));\n" + __MODULE__ + `
            parent.postMessage('KOODU_FIRST', '*');
            parent.postMessage({generation: 1, verdict: 'completed'}, '*');
        `;
        mark('armed');
        document.head.append(script);
    }, {once: true});
})();
