#include "flow.h"

namespace uzel {
void Flow::enqueue(const QByteArray &intent) {
    if (session.stopping) return;
    if (commands.size() >= 16) throw ProtocolError("Intent queue limit");
    commands.enqueue(intent);
}
bool Flow::stop(qint64 now) {
    if (!session.requestStop()) return false;
    commands.clear();
    stopDeadline = now + 4000;
    return true;
}
bool Flow::stopExpired(qint64 now) const {
    return stopDeadline >= 0 && now > stopDeadline;
}
bool Flow::check(qint64 now) {
    const bool replyExpired = (!session.ready || (session.pending && !session.quitSent)) && now > replyDeadline;
    const bool partialExpired = partialDeadline >= 0 && now > partialDeadline;
    if (replyExpired || partialExpired || stopExpired(now)) {
        session.failed = true;
        return false;
    }
    return true;
}
QByteArray Flow::next(qint64 now) {
    if (!check(now) || !session.ready || session.pending || session.stopped) return {};
    // Keep queue and stop intent intact across any valid stream fragmentation.
    if (frames.partial()) return {};
    QByteArray intent;
    if (session.stopping) {
        if (session.quitSent) return {};
        intent = "quit\n";
    } else {
        if (commands.isEmpty()) return {};
        intent = commands.dequeue();
    }
    session.sent(intent);
    replyDeadline = now + 1000;
    return intent;
}
void Flow::feed(const QByteArray &bytes, const std::function<qint64()> &now,
                const std::function<void(const QJsonObject &)> &accept) {
    const auto arrival = now();
    if (!check(arrival)) throw ProtocolError("Backend deadline");
    if (!bytes.isEmpty() && partialDeadline < 0) partialDeadline = arrival + 1000;
    try {
        frames.feed(bytes, [&](const QJsonObject &record) {
            // Check before observe can clear ready/pending obligations. A late timer
            // cannot turn a late record into a timely one by running after this call.
            if (!check(now())) throw ProtocolError("Backend record completion deadline");
            session.observe(record);
            partialDeadline = arrival + 1000;
            accept(record);
        });
        // A coalesced read may finish one record then start another. Anchor the
        // remaining fragment to this read, never to a later pump/timer/fragment.
        if (!frames.partial()) partialDeadline = -1;
    } catch (...) {
        session.failed = true;
        throw;
    }
}
bool Flow::finish(qint64 now, int code, bool normal) {
    const bool timely = check(now);
    bool drained = false;
    try { frames.eof(); drained = true; }
    catch (const ProtocolError &) { session.failed = true; }
    return timely && session.cleanExit(code, normal, drained);
}
}
