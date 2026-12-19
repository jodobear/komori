#include "window.h"
#include <QApplication>
#include <QFileInfo>
#include <QSocketNotifier>
#include <cerrno>
#include <csignal>
#include <cstdio>
#include <fcntl.h>
#include <unistd.h>

namespace {
int interruptWrite = -1;
extern "C" void interruptHandler(int) {
    const int saved = errno;
    const char byte = 1;
    // Async-signal-safe, nonblocking. Full pipe already contains wakeup bytes.
    const auto ignored = ::write(interruptWrite, &byte, 1);
    (void)ignored;
    errno = saved;
}
}
int main(int argc, char **argv) {
    // Validate before QApplication can interpret or remove Qt-specific arguments.
    if (argc != 3 || QByteArray(argv[1]) != "--backend") {
        std::fputs("usage: uzel-desktop --backend ABSOLUTE_EXECUTABLE\n", stderr); return 2;
    }
    const QString backend = QString::fromLocal8Bit(argv[2]);
    QFileInfo file(backend);
    if (!file.isAbsolute() || !file.isFile() || !file.isExecutable()) {
        std::fputs("backend must be an absolute executable file\n", stderr); return 2;
    }
    int wake[2];
    if (::pipe2(wake, O_NONBLOCK | O_CLOEXEC) != 0) { std::perror("signal pipe"); return 2; }
    interruptWrite = wake[1];
    struct sigaction action {}, previous {};
    action.sa_handler = interruptHandler;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGINT, &action, &previous) != 0) {
        std::perror("sigaction"); ::close(wake[0]); ::close(wake[1]); return 2;
    }
    int result;
    {
        // No backend arguments become QApplication platform/plugin options.
        int qtArgc = 1;
        QApplication app(qtArgc, argv);
        QApplication::setQuitOnLastWindowClosed(false);
        QApplication::setApplicationName("Uzel desktop panels");
        Window window(backend);
        QSocketNotifier signalWake(wake[0], QSocketNotifier::Read, &window);
        QObject::connect(&signalWake, &QSocketNotifier::activated, &window, [&] {
            char bytes[128];
            while (::read(wake[0], bytes, sizeof bytes) > 0) {}
            window.stop();
        });
        window.show();
        result = app.exec();
    }
    sigaction(SIGINT, &previous, nullptr);
    ::close(wake[0]); ::close(wake[1]);
    return result;
}
