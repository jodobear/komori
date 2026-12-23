// Runs only in the extension's private world of a bound child frame.
(async (attempt, report) => {
    const denied = error => error?.name === 'SecurityError' || error?.name === 'NotAllowedError';
    async function observe(operation, classify) {
        let result;
        try {
            result = operation();
        } catch (error) {
            return denied(error) ? 'denied-sync' : 'threw-sync';
        }
        try {
            result = await result;
        } catch (error) {
            return denied(error) ? 'denied-async' : 'rejected-async';
        }
        return classify(result);
    }

    function database(marker) {
        // Open may throw synchronously. Request failures and transaction aborts reject.
        const request = window.indexedDB.open('komori-bound-storage', 1);
        return new Promise((resolve, reject) => {
            request.onupgradeneeded = () => request.result.createObjectStore('markers');
            request.onerror = () => reject(request.error);
            request.onsuccess = () => {
                const db = request.result;
                try {
                    const tx = db.transaction('markers', marker === undefined ? 'readonly' : 'readwrite');
                    const store = tx.objectStore('markers');
                    const row = marker === undefined ? store.get('key') : store.put(marker, 'key');
                    tx.onabort = () => {
                        db.close();
                        reject(tx.error);
                    };
                    tx.oncomplete = () => {
                        db.close();
                        resolve(row.result);
                    };
                } catch (error) {
                    db.close();
                    reject(error);
                }
            };
        });
    }

    // Cache keys are absolute. Construct and read Response objects locally.
    const cacheKey = 'http://127.0.0.1:38765/komori-bound-storage';
    function cache(marker) {
        return window.caches.open('komori-bound-storage').then(async opened => {
            if (marker !== undefined) {
                await opened.put(cacheKey, new Response(marker));
                return;
            }
            const response = await opened.match(cacheKey);
            return response === undefined ? null : await response.text();
        });
    }

    async function sample(name, available, access) {
        const api = await observe(available, available => available ? 'present' : 'unavailable');
        if (api === 'unavailable') return [name, api, api, api];
        const marker = attempt + '-' + name;
        const prefix = attempt.slice(0, 32) + '-';
        const classify = value => {
            if (value == null) return 'absent';
            if (value === '') return name === 'cookie' ? 'empty' : 'foreign';
            // Keep only trial marker strings. Never log arbitrary store values.
            return typeof value === 'string' && value.startsWith(prefix) &&
                /^[12]-[1-4]-(cookie|local|idb|cache)$/.test(value.slice(prefix.length))
                ? value : 'foreign';
        };
        const before = await observe(access, classify);
        const write = await observe(() => access(marker), () => 'done');
        const after = await observe(access, classify);
        return [name, before, write, after];
    }

    const cookie = 'komori_bound_storage=';
    function accessCookie(marker) {
        if (marker !== undefined) {
            document.cookie = cookie + marker + '; Path=/';
            return;
        }
        const value = document.cookie;
        if (value === '') return '';
        return value.startsWith(cookie) ? value.slice(cookie.length) : false;
    }

    const stores = await Promise.all([
        sample('cookie', () => 'cookie' in document, accessCookie),
        sample('local', () => 'localStorage' in window, marker => {
            const storage = window.localStorage;
            return marker === undefined ? storage.getItem('komori-bound-storage')
                : storage.setItem('komori-bound-storage', marker);
        }),
        sample('idb', () => 'indexedDB' in window, database),
        sample('cache', () => 'caches' in window, cache),
    ]);
    report(JSON.stringify(stores));
})
