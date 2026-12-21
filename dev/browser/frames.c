// Fixed lab observer. Staging trials also install a single-use listener.
#include <webkit/webkit-web-process-extension.h>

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
                                  "armed-2", "control-2", "first-2", "failed-2"};
    g_autoptr(JSCContext) context = webkit_frame_get_js_context(frame);
    g_autoptr(JSCValue) window = jsc_context_get_global_object(context);
    for (size_t i = 0; i < G_N_ELEMENTS(names); i++) {
        g_autofree char *event = g_strconcat("KOODU_TEST-", names[i], NULL);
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

// Passive count on the trusted parent. Never read a payload or retain a port.
static void message(JSCValue *event, gpointer unused)
{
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

static void disposed(gpointer data, GObject *object)
{
    g_printerr("KFRAME release %s\n", (char *)data);
    g_free(data);
}

static void cleared(WebKitScriptWorld *world, WebKitWebPage *page, WebKitFrame *frame, gpointer unused)
{
    char *ids = g_strdup_printf("%" G_GUINT64_FORMAT " %" G_GUINT64_FORMAT " %d",
        webkit_web_page_get_id(page), webkit_frame_get_id(frame), webkit_frame_is_main_frame(frame));
    g_printerr("KFRAME window %s\n", ids);
    g_object_weak_ref(G_OBJECT(frame), disposed, ids);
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
    g_signal_connect(webkit_script_world_get_default(), "window-object-cleared", G_CALLBACK(cleared), NULL);
}
