#include "window.h"
#include <QApplication>
#include <QCloseEvent>
#include <QFontDatabase>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QPushButton>
#include <QShortcut>
#include <QVBoxLayout>

namespace {
QLabel *label(const QString &text, QWidget *parent) {
    auto *widget = new QLabel(text, parent);
    widget->setTextFormat(Qt::PlainText);
    widget->setTextInteractionFlags(Qt::TextSelectableByMouse);
    widget->setAccessibleName(text);
    return widget;
}
}
Window::Window(const QString &backend) {
    setWindowTitle("Uzel | Trusted desktop panels");
    resize(1240, 760);
    setMinimumSize(1160, 720);
    setStyleSheet(
        "QWidget { background: #101923; color: #f1f5f9; font-size: 16px; }"
        "QGroupBox { border: 1px solid #718096; border-radius: 6px; margin-top: 14px; padding: 12px; }"
        "QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; }"
        "QPushButton { background: #243b53; border: 1px solid #9fb3c8; border-radius: 4px; padding: 7px 9px; }"
        "QPushButton:hover { background: #345575; }"
        "QPushButton:focus { border: 3px solid #fbd38d; }"
        "QPushButton:pressed { background: #466e94; }");
    auto *root = new QVBoxLayout(this);
    root->setContentsMargins(20, 10, 20, 10);
    root->setSpacing(4);
    auto *title = label("Uzel desktop panels", this);
    title->setStyleSheet("font-size: 26px; font-weight: bold;"); root->addWidget(title);
    root->addWidget(label("Trusted host controls. Scripted signed sources; no live relay connection.", this));
    lifecycle = label("Starting private backend", this); root->addWidget(lifecycle);
    auto *columns = new QHBoxLayout;
    auto button = [this](QVBoxLayout *layout, const QString &name, const QString &key, const QByteArray &intent) {
        auto *b = new QPushButton(name + " [" + key + "]", this);
        b->setAccessibleName(name + " " + key);
        b->setMinimumHeight(34);
        layout->addWidget(b);
        connect(b, &QPushButton::clicked, this, [this, intent] { enqueue(intent); });
        auto *shortcut = new QShortcut(QKeySequence(key), this);
        shortcut->setContext(Qt::WindowShortcut);
        connect(shortcut, &QShortcut::activated, b, &QPushButton::click);
    };
    for (int i = 0; i < 2; ++i) {
        QString slot = i == 0 ? "A" : "B";
        auto *panel = new QGroupBox("Caller " + slot, this);
        auto *layout = new QVBoxLayout(panel);
        phases[i] = label("Awaiting backend", panel); layout->addWidget(phases[i]);
        auto *controls = new QHBoxLayout;
        auto *host = new QGroupBox("Host authority", panel);
        host->setMinimumHeight(180);
        auto *hostLayout = new QVBoxLayout(host);
        auto *caller = new QGroupBox("Caller lifecycle", panel);
        auto *callerLayout = new QVBoxLayout(caller);
        int base = i * 5;
        button(hostLayout, "Approve", QString("F%1").arg(base + 1), "approve " + slot.toLatin1() + "\n");
        button(hostLayout, "Deny", QString("F%1").arg(base + 2), "deny " + slot.toLatin1() + "\n");
        button(hostLayout, "Suspend grant", QString("F%1").arg(base + 3), "suspend " + slot.toLatin1() + "\n");
        button(callerLayout, "Reconnect", QString("F%1").arg(base + 4), "reconnect " + slot.toLatin1() + "\n");
        button(callerLayout, "Close caller", QString("F%1").arg(base + 5), "close " + slot.toLatin1() + "\n");
        callerLayout->addStretch(); controls->addWidget(host); controls->addWidget(caller); layout->addLayout(controls);
        button(layout, "Next signed fixture", QString("Ctrl+%1").arg(i + 1), "next " + slot.toLatin1() + "\n");
        details[i] = label("No current snapshot", panel);
        details[i]->setStyleSheet("font-family: monospace; font-size: 12px;");
        details[i]->ensurePolished();
        // panelText has six lines; reserve their actual styled font height.
        details[i]->setMinimumHeight(details[i]->fontMetrics().lineSpacing() * 6);
        layout->addWidget(details[i]);
        columns->addWidget(panel);
    }
    root->addLayout(columns);
    status = label("Waiting for first authoritative observation", this);
    status->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));
    status->setStyleSheet("background: #f1f5f9; color: #101923; padding: 10px; font-size: 17px;");
    status->setWordWrap(false); root->addWidget(status);
    auto *stopButton = new QPushButton("Stop owner [F12]", this); root->addWidget(stopButton);
    connect(stopButton, &QPushButton::clicked, this, &Window::stop);
    auto *stopKey = new QShortcut(QKeySequence("F12"), this);
    stopKey->setContext(Qt::WindowShortcut);
    connect(stopKey, &QShortcut::activated, stopButton, &QPushButton::click);
    child.setProcessChannelMode(QProcess::SeparateChannels);
    connect(&child, &QProcess::readyReadStandardOutput, this, &Window::readOutput);
    connect(&child, &QProcess::readyReadStandardError, this, &Window::readErrors);
    connect(&child, &QProcess::bytesWritten, this, [this] { pump(); });
    connect(&child, &QProcess::finished, this, &Window::finish);
    connect(&child, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        failure("Backend process error: " + child.errorString());
        if (error == QProcess::FailedToStart)
            QTimer::singleShot(0, this, [] { QCoreApplication::exit(2); });
    });
    connect(&watchdog, &QTimer::timeout, this, [this] {
        auto now = clock.elapsed();
        if (flow.stopExpired(now) && child.state() != QProcess::NotRunning) {
            if (!forced) {
                forced = true; session.failed = true; lifecycle->setText("Failed: shutdown deadline; killing owned child");
                child.kill();
            }
            return;
        }
        if (!flow.check(now))
            failure("Backend readiness/reply deadline");
        pump();
    });
    clock.start(); watchdog.start(10);
    child.start(backend, {}, QIODevice::ReadWrite);
}
void Window::enqueue(const QByteArray &command) {
    try { flow.enqueue(command); pump(); }
    catch (const std::exception &e) { failure(QString::fromUtf8(e.what())); }
}
void Window::pump() {
    if (child.state() != QProcess::Running || forced || child.bytesToWrite() != 0) return;
    if (!flow.check(clock.elapsed())) { failure("Backend deadline"); return; }
    try {
        auto intent = flow.next(clock.elapsed());
        if (!intent.isEmpty() && child.write(intent) != intent.size())
            throw uzel::ProtocolError("command pipe write failed");
    } catch (const std::exception &e) { failure(QString::fromUtf8(e.what())); }
}
void Window::readOutput() {
    try {
        // Bound each read and accumulated JSON frame. QProcess buffers are drained
        // every notification; total protocol bytes additionally capped by Frames.
        child.setReadChannel(QProcess::StandardOutput);
        while (child.bytesAvailable() > 0) {
            auto bytes = child.read(4096);
            if (bytes.isEmpty()) break;
            flow.feed(bytes, [this] { return clock.elapsed(); }, [this](const QJsonObject &record) {
                status->setText(uzel::statusText(record));
                const auto panels = record["panels"].toObject();
                for (int i = 0; i < 2; ++i) {
                    auto p = panels[i == 0 ? "A" : "B"].toObject();
                    phases[i]->setText("State: " + p["phase"].toString());
                    auto phase = p["phase"].toString();
                    QString color = phase == "active" ? "#9ae6b4" : phase == "approved" ? "#90cdf4" : "#fbd38d";
                    phases[i]->setStyleSheet("font-weight: bold; color: " + color + ";");
                    details[i]->setText(uzel::panelText(p));
                }
                if (session.failed) failure("Backend stopped without clean quit acknowledgement");
                else if (session.stopped) lifecycle->setText("Stopped observed; waiting for child exit and pipe drain");
                else if (!session.stopping) lifecycle->setText("Private backend ready; displaying current observation");
            });
        }
        pump();
    } catch (const std::exception &e) { failure(QString::fromUtf8(e.what())); }
}
void Window::readErrors() {
    child.setReadChannel(QProcess::StandardError);
    while (child.bytesAvailable() > 0) {
        auto bytes = child.read(4096); if (bytes.isEmpty()) break;
        stderrBytes += bytes.size();
        failure(stderrBytes > 65536 ? "Backend stderr limit" : "Unexpected backend stderr");
        if (stderrBytes > 65536) { forced = true; child.kill(); break; }
    }
    child.setReadChannel(QProcess::StandardOutput);
}
void Window::stop() {
    if (flow.stop(clock.elapsed())) {
        lifecycle->setText("Stopping owner; awaiting stopped observation and child exit");
    }
    pump();
}
void Window::failure(const QString &why) {
    // Preserve failure even if a later quit happens to succeed.
    session.failed = true;
    // Do not recursively pump a failed/expired transport. Timer owns cleanup.
    flow.stop(clock.elapsed());
    lifecycle->setText("Failed: " + why);
}
void Window::finish(int code, QProcess::ExitStatus exitStatus) {
    watchdog.stop(); readOutput(); readErrors();
    const bool completed = flow.finish(clock.elapsed(), code, exitStatus == QProcess::NormalExit);
    bool clean = !forced && stderrBytes == 0 && completed;
    QTimer::singleShot(0, this, [this, clean, code, exitStatus] {
        const bool timely = flow.finish(clock.elapsed(), code, exitStatus == QProcess::NormalExit);
        QCoreApplication::exit(clean && timely ? 0 : 2);
    });
}
void Window::closeEvent(QCloseEvent *event) { event->ignore(); stop(); }
