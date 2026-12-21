// WebKitGTK lab observer. No JS calls. Emit only fixed fixture markers.
#include <webkit/webkit-web-process-extension.h>

static void message(WebKitWebPage *page, WebKitConsoleMessage *msg, gpointer data)
{
    const char *text = webkit_console_message_get_text(msg);
    if (g_str_has_prefix(text, "KOODU_TEST ")) {
        const char *value = text + sizeof("KOODU_TEST ") - 1;
        if (g_regex_match_simple("\\A(armed|control|first|failed)-[12]\\z", value, 0, 0))
            g_printerr("KFRAME marker %s\n", value);
        else
            g_printerr("KFRAME invalid marker\n");
    }
}

static void created(WebKitWebProcessExtension *extension, WebKitWebPage *page, gpointer data)
{
    g_signal_connect(page, "console-message-sent", G_CALLBACK(message), NULL);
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
}

G_MODULE_EXPORT void webkit_web_process_extension_initialize(WebKitWebProcessExtension *extension)
{
    g_printerr("KFRAME init\n");
    g_signal_connect(extension, "page-created", G_CALLBACK(created), NULL);
    g_signal_connect(webkit_script_world_get_default(), "window-object-cleared", G_CALLBACK(cleared), NULL);
}
