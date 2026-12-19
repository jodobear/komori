#pragma once
#include <QByteArray>
#include <QJsonObject>
#include <QString>
#include <functional>
#include <stdexcept>

namespace uzel {
constexpr qsizetype lineLimit = 16384;
constexpr qsizetype outputLimit = 2 * 1024 * 1024;
class ProtocolError : public std::runtime_error {
public:
    explicit ProtocolError(const char *message) : std::runtime_error(message) {}
};
// No widgets, processes, clocks or fixture answers. Callers supply observed bytes.
class Frames {
public:
    void feed(const QByteArray &bytes, const std::function<void(const QJsonObject &)> &accept);
    void eof() const;
    bool partial() const { return !buffer.isEmpty(); }
private:
    QByteArray buffer;
    qsizetype total = 0;
};
QString statusText(const QJsonObject &record);
QString panelText(const QJsonObject &panel);
class Session {
public:
    void sent(const QByteArray &command);
    void observe(const QJsonObject &record);
    bool requestStop();
    void fail() { failed = true; requestStop(); }
    bool cleanExit(int code, bool normal, bool drained) const;
    bool ready = false;
    bool pending = false;
    bool stopping = false;
    bool quitSent = false;
    bool stopped = false;
    bool failed = false;
    QJsonObject current;
private:
    qint64 sequence = 0;
    qint64 acknowledgements = 0;
    qint64 elapsed = 0;
};
}
