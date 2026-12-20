// WebKitGTK test extension. No JavaScript calls and no access to page data.
#include <webkit/webkit-web-process-extension.h>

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
    g_signal_connect(webkit_script_world_get_default(), "window-object-cleared", G_CALLBACK(cleared), NULL);
}
