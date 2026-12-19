#pragma once
#include "flow.h"
#include <QElapsedTimer>
#include <QLabel>
#include <QProcess>
#include <QTimer>
#include <QWidget>
#include <array>

class Window final : public QWidget {
public:
    explicit Window(const QString &backend);
    void stop();
protected:
    void closeEvent(QCloseEvent *event) override;
private:
    uzel::Flow flow;
    uzel::Session &session = flow.session;
    QProcess child;
    QTimer watchdog;
    QElapsedTimer clock;
    QLabel *status;
    QLabel *lifecycle;
    std::array<QLabel *, 2> details;
    std::array<QLabel *, 2> phases;
    qsizetype stderrBytes = 0;
    bool forced = false;
    void enqueue(const QByteArray &command);
    void pump();
    void readOutput();
    void readErrors();
    void failure(const QString &why);
    void finish(int code, QProcess::ExitStatus exitStatus);
};
