#include "protocol.h"
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonParseError>
#include <QRegularExpression>
#include <QSet>
#include <cmath>

namespace uzel {
namespace {
void require(bool ok, const char *why) { if (!ok) throw ProtocolError(why); }
// QJsonDocument accepts duplicate keys. Inspect every object before decoding.
// Qt still owns JSON grammar/UTF-8 validation; this walk only owns key uniqueness.
class UniqueKeys {
public:
    explicit UniqueKeys(const QByteArray &bytes) : data(bytes) {}
    void check() { value(0); space(); require(pos == data.size(), "trailing JSON"); }
private:
    const QByteArray &data;
    qsizetype pos = 0;
    void space() { while (pos < data.size() && QByteArray(" \r\n\t").contains(data[pos])) ++pos; }
    char peek() { space(); require(pos < data.size(), "incomplete JSON"); return data[pos]; }
    QByteArray string() {
        require(peek() == '"', "JSON key/string required");
        const auto start = pos++;
        while (pos < data.size()) {
            char c = data[pos++];
            if (c == '"') return data.mid(start, pos - start);
            if (c == '\\') { require(pos < data.size(), "truncated escape"); ++pos; }
        }
        throw ProtocolError("unterminated string");
    }
    void value(int depth) {
        require(depth < 32, "JSON nesting limit");
        char c = peek();
        if (c == '"') { string(); return; }
        if (c == '{' || c == '[') {
            ++pos;
            const char end = c == '{' ? '}' : ']';
            QSet<QString> keys;
            if (peek() == end) { ++pos; return; }
            for (;;) {
                if (c == '{') {
                    auto raw = string();
                    auto key = QJsonDocument::fromJson("[" + raw + "]").array().at(0).toString();
                    require(!keys.contains(key), "duplicate JSON key");
                    keys.insert(key);
                    require(peek() == ':', "JSON colon required"); ++pos;
                }
                value(depth + 1);
                char separator = peek(); ++pos;
                if (separator == end) break;
                require(separator == ',', "JSON separator required");
            }
            return;
        }
        const auto start = pos;
        while (pos < data.size() && !QByteArray(",]} \r\n\t").contains(data[pos])) ++pos;
        require(pos > start, "JSON value required");
    }
};
void keys(const QJsonObject &o, const QStringList &expected) {
    auto actual = o.keys(); auto wanted = expected;
    actual.sort(); wanted.sort(); require(actual == wanted, "unexpected JSON fields");
}
qint64 number(const QJsonValue &v) {
    require(v.isDouble(), "integer required");
    double d = v.toDouble();
    require(std::isfinite(d) && d >= 0 && d <= 9007199254740991.0 && std::floor(d) == d,
            "invalid unsigned integer");
    return static_cast<qint64>(d);
}
QString text(const QJsonValue &v) {
    require(v.isString(), "string required");
    auto s = v.toString();
    for (auto c : s) require(c.unicode() >= 32 && c.unicode() <= 126, "non-ASCII protocol text");
    return s;
}
void nullableText(const QJsonValue &v) { require(v.isNull() || v.isString(), "nullable string required"); if (!v.isNull()) text(v); }
void boolean(const QJsonValue &v) { require(v.isBool(), "boolean required"); }
void id(const QJsonValue &v) {
    require(QRegularExpression("^[0-9a-f]{64}$").match(text(v)).hasMatch(), "invalid event ID");
}
void event(const QJsonValue &v) {
    require(v.isObject(), "event object required"); auto o = v.toObject();
    keys(o, {"id","pubkey","created_at","kind","tags","content","sig"});
    id(o["id"]); id(o["pubkey"]); number(o["created_at"]); number(o["kind"]);
    require(o["content"].isString() && o["tags"].isArray(), "event content/tags required");
    require(QRegularExpression("^[0-9a-f]{128}$").match(text(o["sig"])).hasMatch(), "signature encoding");
    for (auto row : o["tags"].toArray()) {
        require(row.isArray(), "tag array required");
        for (auto field : row.toArray()) require(field.isString(), "tag string required");
    }
}
void snapshot(const QJsonObject &s, const QString &slot) {
    keys(s, {"results","cache","current","revision","diagnostics","source","caller","pending_read","queued_callbacks","terminal"});
    require(text(s["caller"]) == slot, "wrong snapshot caller");
    require(text(s["source"]) == (slot == "A" ? "wss://r1.example/" : "wss://r2.example/"), "wrong source");
    number(s["revision"]); number(s["queued_callbacks"]); boolean(s["pending_read"]); nullableText(s["terminal"]);
    if (!s["current"].isNull()) id(s["current"]);
    require(s["results"].isArray() && s["cache"].isArray() && s["diagnostics"].isArray(), "snapshot arrays required");
    for (auto e : s["results"].toArray()) id(e);
    for (auto entry : s["cache"].toArray()) {
        require(entry.isArray(), "cache entry required"); auto pair = entry.toArray();
        require(pair.size() == 2 && pair[1].isArray(), "cache pair required"); event(pair[0]);
        for (auto source : pair[1].toArray()) text(source);
    }
    for (auto diagnostic : s["diagnostics"].toArray()) text(diagnostic);
}
void validate(const QJsonObject &o) {
    keys(o, {"v","seq","ack","event","error","elapsed_ms","stopped","active","admitted","panels","deliveries"});
    require(number(o["v"]) == 1, "protocol version");
    number(o["seq"]); number(o["elapsed_ms"]); number(o["admitted"]);
    if (!o["ack"].isNull()) number(o["ack"]);
    text(o["event"]); nullableText(o["error"]); boolean(o["stopped"]);
    require(o["panels"].isObject() && o["deliveries"].isArray(), "panels/deliveries required");
    auto panels = o["panels"].toObject(); keys(panels, {"A","B"});
    int active = 0;
    for (auto slot : {QString("A"), QString("B")}) {
        require(panels[slot].isObject(), "panel object required"); auto p = panels[slot].toObject();
        keys(p, {"phase","approved","incarnation","snapshot"}); boolean(p["approved"]); nullableText(p["incarnation"]);
        auto phase = text(p["phase"]);
        require(QStringList({"waiting","approved","active","suspended","denied","closed","stopped","timed_out","expired"}).contains(phase), "unknown phase");
        if (!p["incarnation"].isNull()) require(QRegularExpression("^" + slot + "[1-9][0-9]*$").match(text(p["incarnation"])).hasMatch(), "invalid incarnation");
        require(p["snapshot"].isNull() || p["snapshot"].isObject(), "snapshot object required");
        if (p["snapshot"].isObject()) snapshot(p["snapshot"].toObject(), slot);
        const bool live = phase == "active" || phase == "timed_out";
        require(live == p["snapshot"].isObject() && live == !p["incarnation"].isNull(), "phase/snapshot mismatch");
        require(p["approved"].toBool() == (live || phase == "approved"), "phase/approval mismatch");
        if (live) ++active;
        if (o["stopped"].toBool()) require(phase == "stopped", "stop retains panel");
    }
    require(number(o["active"]) == active, "active count mismatch");
    for (auto entry : o["deliveries"].toArray()) {
        require(entry.isObject(), "delivery object required"); auto d = entry.toObject();
        keys(d, {"slot","incarnation","id"}); id(d["id"]);
        auto slot = text(d["slot"]); require(panels.contains(slot), "delivery slot");
        require(!d["incarnation"].isNull() && d["incarnation"] == panels[slot].toObject()["incarnation"], "stale delivery");
    }
}
QString orNone(const QJsonValue &v) { return v.isNull() ? "none" : v.toString(); }
}
void Frames::feed(const QByteArray &bytes, const std::function<void(const QJsonObject &)> &accept) {
    require(bytes.size() <= outputLimit - total, "stdout total limit"); total += bytes.size();
    for (char c : bytes) {
        buffer.append(c); require(buffer.size() <= lineLimit, "record size limit");
        if (c != '\n') continue;
        QJsonParseError error;
        auto doc = QJsonDocument::fromJson(buffer, &error);
        require(error.error == QJsonParseError::NoError && doc.isObject(), "invalid JSON record");
        UniqueKeys(buffer).check(); auto o = doc.object(); validate(o);
        buffer.clear(); accept(o);
    }
}
void Frames::eof() const { require(buffer.isEmpty(), "truncated output record"); }
void Session::sent(const QByteArray &command) {
    require(ready && !pending && !stopped, "command ordering");
    static const QSet<QByteArray> commands = {"approve A\n","approve B\n","deny A\n","deny B\n","suspend A\n","suspend B\n","reconnect A\n","reconnect B\n","close A\n","close B\n","next A\n","next B\n","quit\n"};
    require(commands.contains(command), "invalid intent");
    require(!stopping || command == "quit\n", "command after stop request");
    if (command == "quit\n") { require(!quitSent, "duplicate quit"); quitSent = true; stopping = true; }
    pending = true;
}
void Session::observe(const QJsonObject &o) {
    validate(o);
    require(!stopped && number(o["seq"]) == sequence, "sequence order");
    require(number(o["elapsed_ms"]) >= elapsed, "clock moved backwards");
    auto kind = o["event"].toString();
    if (!ready) {
        require(kind == "ready" && o["ack"].isNull() && !o["stopped"].toBool() && o["error"].isNull(), "missing ready");
        require(number(o["active"]) == 0 && number(o["admitted"]) == 0, "ready has work");
        ready = true;
    } else if (kind == "ack" || kind == "stopped") {
        if (kind == "stopped" && o["ack"].isNull()) { failed = true; }
        else {
            require(pending && number(o["ack"]) == acknowledgements + 1, "ack order");
            ++acknowledgements; pending = false;
        }
        if (kind == "stopped") {
            stopped = true;
            require(o["stopped"].toBool() && number(o["active"]) == 0, "invalid stopped record");
            if (!quitSent || !o["error"].isNull()) failed = true;
        } else require(!o["stopped"].toBool() && !quitSent, "ack after quit");
    } else {
        require((kind == "timeout" || kind == "expired") && o["ack"].isNull() && !o["stopped"].toBool() && o["error"].isNull(), "unexpected event");
        bool timed = false;
        for (auto v : o["panels"].toObject()) if (v.toObject()["phase"] == (kind == "expired" ? "expired" : "timed_out")) timed = true;
        require(timed, "event without matching terminal panel");
    }
    ++sequence; elapsed = number(o["elapsed_ms"]); current = o;
}
bool Session::requestStop() { if (stopping) return false; stopping = true; return true; }
bool Session::cleanExit(int code, bool normal, bool drained) const {
    return !failed && stopping && quitSent && stopped && !pending && normal && code == 0 && drained;
}
QString statusText(const QJsonObject &o) {
    QStringList lines = {"STATUS BEGIN", QString("SEQ %1 READS %2 ACTIVE %3").arg(number(o["seq"])).arg(number(o["admitted"])).arg(number(o["active"])), "ERROR " + orNone(o["error"])};
    for (auto slot : {QString("A"), QString("B")}) {
        auto p = o["panels"].toObject()[slot].toObject(); auto s = p["snapshot"].toObject();
        lines << slot + " " + p["phase"].toString() + " " + orNone(p["incarnation"]);
        lines << slot + " SOURCE " + (s.isEmpty() ? "none" : s["source"].toString());
        lines << QString("%1 REV %2 ID %3").arg(slot).arg(s.isEmpty() ? 0 : number(s["revision"])).arg(s.isEmpty() || s["current"].isNull() ? "none" : s["current"].toString().left(12));
    }
    lines << "STATUS END"; return lines.join('\n');
}
QString panelText(const QJsonObject &p) {
    auto s = p["snapshot"].toObject();
    if (s.isEmpty()) return "No current snapshot";
    QStringList diagnostics;
    for (auto d : s["diagnostics"].toArray()) diagnostics << d.toString();
    return QString("Current ID\n%1\nPending read: %2    Queued callbacks: %3\nResults: %4    Cache entries: %5\nTerminal: %6\nDiagnostics: %7")
        .arg(orNone(s["current"])).arg(s["pending_read"].toBool() ? "yes" : "no")
        .arg(number(s["queued_callbacks"])).arg(s["results"].toArray().size()).arg(s["cache"].toArray().size())
        .arg(orNone(s["terminal"]), diagnostics.isEmpty() ? "none" : diagnostics.join(", "));
}
}
