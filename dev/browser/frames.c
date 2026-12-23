// Fixed lab observer. Staging trials also install a single-use listener.
#include <webkit/webkit-web-process-extension.h>
#include <string.h>
#include <unistd.h>

static void marker(gpointer record)
{
    if (g_str_has_suffix(record, " first-1") && g_file_test("/lab/stage.js", G_FILE_TEST_EXISTS)) {
        // Check the actual module at entry, independently of the generator.
        JSCContext *context = jsc_context_get_current();
        g_autoptr(JSCValue) value = jsc_context_evaluate(context,
            "document.scripts.length === 2 && document.scripts[1].type === 'module'"
            " && document.scripts[1].textContent", -1);
        g_autofree char *source = jsc_value_to_string(value);
        g_autofree char *hash = g_compute_checksum_for_string(G_CHECKSUM_SHA256, source, -1);
        g_printerr("KFRAME marker %s %s\n", (char *)record, hash);
        return;
    }
    g_printerr("KFRAME marker %s\n", (char *)record);
}

static void observe(WebKitFrame *frame)
{
    static const char *names[] = {"armed-1", "control-1", "first-1", "failed-1",
                                  "armed-2", "control-2", "first-2", "failed-2",
                                  "armed-3", "first-3"};
    g_autoptr(JSCContext) context = webkit_frame_get_js_context(frame);
    g_autoptr(JSCValue) window = jsc_context_get_global_object(context);
    for (size_t i = 0; i < G_N_ELEMENTS(names); i++) {
        g_autofree char *event = g_strconcat("KOMORI_TEST-", names[i], NULL);
        char *record = g_strdup_printf("%" G_GUINT64_FORMAT " %s",
            webkit_frame_get_id(frame), names[i]);
        g_autoptr(JSCValue) listener = jsc_value_new_function(context, NULL,
            G_CALLBACK(marker), record, g_free, G_TYPE_NONE, 0);
        g_autoptr(JSCValue) result = jsc_value_object_invoke_method(window, "addEventListener",
            G_TYPE_STRING, event, JSC_TYPE_VALUE, listener, G_TYPE_NONE);
    }
    if (g_file_test("/lab/stage.js", G_FILE_TEST_EXISTS)) {
        // Only the launcher supplies this frozen, read-only test program.
        g_autofree gchar *script = NULL;
        gsize length;
        if (!g_file_get_contents("/lab/stage.js", &script, &length, NULL))
            g_error("missing staged fixture");
        g_autoptr(JSCValue) result = jsc_context_evaluate(context, script, length);
        if (jsc_context_get_exception(context))
            g_error("staging listener failed");
    }
}

// Parser trial has one fixed parent and at most one live document.
static WebKitWebPage *fixture_page;
static gboolean valid_hello;

// No retained port or author-provided identity crosses into the UI process.
static void message(JSCValue *event, gpointer unused)
{
    if (fixture_page) {
        JSCContext *context = jsc_context_get_current();
        g_autoptr(JSCValue) validate = jsc_context_evaluate(context,
            "(e => e.isTrusted && e.origin === 'null' && document.querySelectorAll('iframe').length === 1"
            " && e.source === document.querySelector('iframe').contentWindow && e.source.length === 0"
            " && e.data?.type === 'napplet.hello' && Object.keys(e.data).length === 1"
            " && e.ports.length === 1 && e.ports[0] instanceof MessagePort)", -1);
        g_autoptr(JSCValue) accepted = jsc_value_function_call(validate, JSC_TYPE_VALUE, event, G_TYPE_NONE);
        if (valid_hello || !jsc_value_is_boolean(accepted) || !jsc_value_to_boolean(accepted))
            g_error("invalid fixture handoff");
        valid_hello = TRUE;
    }
    g_autoptr(JSCValue) ports = jsc_value_object_get_property(event, "ports");
    g_autoptr(JSCValue) length = jsc_value_object_get_property(ports, "length");
    g_printerr("KFRAME message %d\n", jsc_value_to_int32(length));
}

static void observe_parent(WebKitFrame *frame)
{
    g_autoptr(JSCContext) context = webkit_frame_get_js_context(frame);
    g_autoptr(JSCValue) window = jsc_context_get_global_object(context);
    g_autoptr(JSCValue) listener = jsc_value_new_function(context, NULL,
        G_CALLBACK(message), NULL, NULL, G_TYPE_NONE, 1, JSC_TYPE_VALUE);
    g_autoptr(JSCValue) result = jsc_value_object_invoke_method(window, "addEventListener",
        G_TYPE_STRING, "message", JSC_TYPE_VALUE, listener, G_TYPE_NONE);
}

typedef struct {
    char *ids;
    guint workspace_generation;
} Disposal;

static void disposed(gpointer data, GObject *object)
{
    Disposal *record = data;
    g_printerr("KFRAME release %s\n", record->ids);
    if (fixture_page && record->workspace_generation) {
        g_autofree char *name = g_strdup_printf("workspace-released-%u", record->workspace_generation);
        WebKitUserMessage *notice = webkit_user_message_new(
            name, NULL);
        webkit_web_page_send_message_to_view(fixture_page, notice, NULL, NULL, NULL);
    }
    g_free(record->ids);
    g_free(record);
}

// One page and at most one live sandboxed frame in the author trial.
// A second window before disposal invalidates this experiment immediately.
static WebKitFrame *active;
static guint generation;
static WebKitScriptWorld *storage_world;
static char *storage_nonce;
static const char *storage_phase;

static void property_read(const char *caller, gpointer id)
{
    if (g_str_has_prefix(caller, "phase ")) {
        g_printerr("KPHASE %s %s\n", (char *)id, caller + 6);
        return;
    }
    if (g_str_equal(caller, "watch") || g_str_equal(caller, "namespace")) {
        g_printerr("KFRAME %s %s\n", caller, (char *)id);
        return;
    }
    JSCContext *context = jsc_context_get_current();
    g_autoptr(JSCValue) value = jsc_context_evaluate(context,
        "document.scripts.length === 2 && document.scripts[1].type === 'module'"
        " && document.scripts[1].textContent", -1);
    g_autofree char *text = jsc_value_to_string(value);
    g_autofree char *hash = g_compute_checksum_for_string(G_CHECKSUM_SHA256, text, -1);
    g_printerr("KFRAME read %s %s %s\n", (char *)id, caller, hash);
}

static JSCValue *evaluate_file(JSCContext *context, const char *path)
{
    g_autofree char *source = NULL;
    gsize length;
    if (!g_file_get_contents(path, &source, &length, NULL))
        g_error("missing lab program");
    JSCValue *result = jsc_context_evaluate(context, source, length);
    if (jsc_context_get_exception(context) || !jsc_value_is_function(result))
        g_error("invalid lab program");
    return result;
}

static void storage_result(const char *result, gpointer identity)
{
    if (!result || strlen(result) > 1024 || strpbrk(result, "\r\n"))
        g_error("invalid bound storage result");
    g_printerr("KSTORE result %s %" G_GINT64_FORMAT " %s\n",
        (char *)identity, g_get_monotonic_time(), result);
}

static gboolean observe_storage(WebKitWebPage *page, WebKitUserMessage *message, gpointer unused)
{
    const char *name = webkit_user_message_get_name(message);
    if (!g_str_has_prefix(name, "bound-storage-"))
        return FALSE;
    g_autofree char *expected = g_strdup_printf("bound-storage-%u", generation);
    if (page != fixture_page || !active || !g_str_equal(name, expected)
        || webkit_user_message_get_parameters(message)
        || !g_object_steal_data(G_OBJECT(active), "storage-eligible"))
        g_error("storage request outside bound generation");

    g_autoptr(JSCContext) context = webkit_frame_get_js_context_for_script_world(active, storage_world);
    g_autoptr(JSCValue) origin = jsc_context_evaluate(context, "parent !== self && parent === top && self.origin", -1);
    g_autofree char *effective = jsc_value_is_string(origin) ? jsc_value_to_string(origin) : NULL;
    if (g_strcmp0(effective, "null") || g_strcmp0(webkit_frame_get_uri(active), "about:srcdoc"))
        g_error("bound storage expected an opaque srcdoc child");

    g_autofree char *attempt = g_strdup_printf("%s-%s-%u", storage_nonce, storage_phase, generation);
    char *identity = g_strdup_printf("%s %d %" G_GUINT64_FORMAT " %" G_GUINT64_FORMAT " %u",
        attempt, (int)getpid(), webkit_web_page_get_id(page), webkit_frame_get_id(active), generation);
    g_printerr("KSTORE begin %s %" G_GINT64_FORMAT " about:srcdoc null\n",
        identity, g_get_monotonic_time());
    g_autoptr(JSCValue) callback = jsc_value_new_function(context, NULL,
        G_CALLBACK(storage_result), identity, g_free, G_TYPE_NONE, 1, G_TYPE_STRING);
    g_autoptr(JSCValue) probe = evaluate_file(context, "/lab/bound_storage.js");
    g_autoptr(JSCValue) result = jsc_value_function_call(probe,
        G_TYPE_STRING, attempt, JSC_TYPE_VALUE, callback, G_TYPE_NONE);
    if (jsc_context_get_exception(context))
        g_error("bound storage probe failed");
    return TRUE;
}

static void observe_storage_page(WebKitWebProcessExtension *extension, WebKitWebPage *page, gpointer unused)
{
    g_signal_connect(page, "user-message-received", G_CALLBACK(observe_storage), NULL);
}

static gboolean replacement_trial(void)
{
    return g_file_test("/lab/replacement", G_FILE_TEST_EXISTS);
}

static gboolean workspace_transitions(void)
{
    return replacement_trial() || g_file_test("/lab/recovery", G_FILE_TEST_EXISTS);
}

static void report_replacement(const char *report, gpointer unused)
{
    if (!fixture_page || !report || !*report || strlen(report) > 192)
        g_error("invalid replacement report");
    WebKitUserMessage *notice = webkit_user_message_new(
        "workspace-transition", g_variant_new_string(report));
    webkit_web_page_send_message_to_view(fixture_page, notice, NULL, NULL, NULL);
}

static char *release_fixture(gint number, gpointer unused)
{
    if (!active || generation != number)
        g_error("wrong fixture generation");
    g_autoptr(JSCValue) gate = g_object_steal_data(G_OBJECT(active), "gate");
    if (!gate)
        g_error("missing or consumed gate");
    guint64 id = webkit_frame_get_id(active);
    g_autoptr(JSCValue) result = jsc_value_function_call(gate, G_TYPE_NONE);
    if (!jsc_value_is_string(result))
        g_error("no installation verdict");
    char *verdict = jsc_value_to_string(result);
    if (g_str_equal(verdict, "checking-policy")) {
        g_object_set_data_full(G_OBJECT(active), "gate", g_steal_pointer(&gate), g_object_unref);
        return verdict;
    }
    g_printerr("KFRAME gate %" G_GUINT64_FORMAT " %s\n", id, verdict);
    if (g_str_equal(verdict, "observed")) {
        if (!fixture_page || !valid_hello)
            g_error("missing fixture handoff");
        if (storage_world)
            g_object_set_data(G_OBJECT(active), "storage-eligible", GINT_TO_POINTER(1));
        g_autofree char *name = workspace_transitions()
            ? g_strdup_printf("workspace-bound-%u", generation)
            : g_strdup(generation == 1 ? "fixture-first" : "fixture-second");
        WebKitUserMessage *notice = webkit_user_message_new(name, NULL);
        webkit_web_page_send_message_to_view(fixture_page, notice, NULL, NULL, NULL);
    }
    return verdict;
}

static void stage_author(WebKitFrame *frame)
{
    g_autoptr(JSCContext) context = webkit_frame_get_js_context(frame);
    if (webkit_frame_is_main_frame(frame)) {
        // Only the fixed parent can consume the gate. No script arguments,
        // file access, or native command interface in the sandboxed document.
        g_autoptr(JSCValue) release = jsc_value_new_function(context, NULL,
            G_CALLBACK(release_fixture), NULL, NULL, G_TYPE_STRING, 1, G_TYPE_INT);
        jsc_context_set_value(context, "releaseFixture", release);
        if (workspace_transitions()) {
            g_autoptr(JSCValue) report = jsc_value_new_function(context, NULL,
                G_CALLBACK(report_replacement), NULL, NULL, G_TYPE_NONE, 1, G_TYPE_STRING);
            jsc_context_set_value(context, "reportReplacement", report);
        }
        return;
    }
    if (active || ++generation > (replacement_trial() ? 4 : 2))
        g_error("unexpected author window");
    active = frame;
    g_object_add_weak_pointer(G_OBJECT(frame), (gpointer *)&active);
    if (g_file_test("/lab/witness.js", G_FILE_TEST_EXISTS)) {
        g_autoptr(JSCValue) watch = evaluate_file(context, "/lab/witness.js");
        char *id = g_strdup_printf("%" G_GUINT64_FORMAT, webkit_frame_get_id(frame));
        g_autoptr(JSCValue) read = jsc_value_new_function(context, NULL,
            G_CALLBACK(property_read), id, g_free, G_TYPE_NONE, 1, G_TYPE_STRING);
        g_autoptr(JSCValue) result = jsc_value_function_call(watch, JSC_TYPE_VALUE, read, G_TYPE_NONE);
        if (jsc_context_get_exception(context))
            g_error("read observer failed");
    }
    JSCValue *gate = evaluate_file(context, generation == 1 ? "/lab/first.js" : "/lab/second.js");
    g_object_set_data_full(G_OBJECT(frame), "gate", gate, g_object_unref);
}

static void cleared(WebKitScriptWorld *world, WebKitWebPage *page, WebKitFrame *frame, gpointer unused)
{
    gboolean main = webkit_frame_is_main_frame(frame);
    Disposal *record = g_new0(Disposal, 1);
    record->ids = g_strdup_printf("%" G_GUINT64_FORMAT " %" G_GUINT64_FORMAT " %d",
        webkit_web_page_get_id(page), webkit_frame_get_id(frame), main);
    g_printerr("KFRAME window %s\n", record->ids);
    g_object_weak_ref(G_OBJECT(frame), disposed, record);
    if (g_file_test("/lab/parser", G_FILE_TEST_EXISTS)) {
        if (webkit_frame_is_main_frame(frame)) {
            if (fixture_page)
                g_error("unexpected parent replacement");
            fixture_page = page;
            g_object_add_weak_pointer(G_OBJECT(page), (gpointer *)&fixture_page);
        } else {
            valid_hello = FALSE;
        }
    }
    if (g_file_test("/lab/first.js", G_FILE_TEST_EXISTS)) {
        stage_author(frame);
        if (fixture_page && !main && g_file_test("/lab/independent.json", G_FILE_TEST_EXISTS))
            record->workspace_generation = generation;
    }
    gboolean binding = g_file_test("/lab/bind.html", G_FILE_TEST_EXISTS);
    if (webkit_frame_is_main_frame(frame) && binding)
        observe_parent(frame);
    else if (!webkit_frame_is_main_frame(frame) && !binding
             && g_file_test("/lab/plans.json", G_FILE_TEST_EXISTS))
        observe(frame);
}

G_MODULE_EXPORT void webkit_web_process_extension_initialize(WebKitWebProcessExtension *extension)
{
    g_printerr("KFRAME init\n");
    if (g_file_test("/lab/bound_storage.js", G_FILE_TEST_EXISTS)) {
        storage_phase = g_getenv("KOMORI_STORAGE_PHASE");
        if ((g_strcmp0(storage_phase, "1") && g_strcmp0(storage_phase, "2"))
            || !g_file_get_contents("/lab/storage-nonce", &storage_nonce, NULL, NULL)
            || !g_regex_match_simple("\\A[0-9a-f]{32}\\z", storage_nonce, 0, 0))
            g_error("invalid bound storage configuration");
        storage_world = webkit_script_world_new();
        g_signal_connect(extension, "page-created", G_CALLBACK(observe_storage_page), NULL);
    }
    g_signal_connect(webkit_script_world_get_default(), "window-object-cleared", G_CALLBACK(cleared), NULL);
}
