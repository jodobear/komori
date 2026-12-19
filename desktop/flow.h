#pragma once
#include "protocol.h"
#include <QQueue>

namespace uzel {
// Shared transport decisions. Time is monotonic milliseconds since child launch.
// Deadlines are inclusive, matching the frozen maximum-duration contract.
class Flow {
public:
    Session session;
    void enqueue(const QByteArray &intent);
    bool stop(qint64 now);
    QByteArray next(qint64 now);
    void feed(const QByteArray &bytes, const std::function<qint64()> &now,
              const std::function<void(const QJsonObject &)> &accept);
    bool check(qint64 now);
    bool stopExpired(qint64 now) const;
    bool finish(qint64 now, int code, bool normal);
private:
    Frames frames;
    QQueue<QByteArray> commands;
    qint64 replyDeadline = 1000;
    qint64 stopDeadline = -1;
    qint64 partialDeadline = -1;
};
}
