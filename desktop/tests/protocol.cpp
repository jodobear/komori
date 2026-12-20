#include "protocol.h"
#include "flow.h"
#include <QJsonArray>
#include <QJsonDocument>
#include <cstdio>
#include <functional>
#include <vector>

using namespace uzel;
namespace {
void check(bool ok) { if (!ok) throw std::runtime_error("check failed"); }
void rejects(const std::function<void()> &fn) {
    bool refused = false;
    try { fn(); } catch (const ProtocolError &) { refused = true; }
    check(refused);
}
QJsonObject panel(QString phase = "waiting") {
    return {{"phase",phase},{"approved",false},{"incarnation",QJsonValue::Null},{"snapshot",QJsonValue::Null}};
}
QJsonObject record(int seq = 0, QString kind = "ready", QJsonValue ack = QJsonValue::Null) {
    return {{"v",1},{"seq",seq},{"event",kind},{"ack",ack},{"error",QJsonValue::Null},
            {"elapsed_ms",seq * 10},{"stopped",false},{"active",0},{"admitted",0},
            {"panels",QJsonObject{{"A",panel()},{"B",panel()}}},{"deliveries",QJsonArray{}}};
}
QJsonObject finalRecord(int seq = 1, int ack = 1) {
    auto r = record(seq,"stopped",ack); r["stopped"] = true;
    r["panels"] = QJsonObject{{"A",panel("stopped")},{"B",panel("stopped")}}; return r;
}
QJsonObject activeRecord() {
    auto r = record(1,"ack",1);
    QJsonObject s{{"caller","A"},{"source","wss://r1.example/"},{"revision",7},
                  {"current",QString(64,'a')},{"results",QJsonArray{}},{"cache",QJsonArray{}},
                  {"diagnostics",QJsonArray{"InvalidInput"}},{"pending_read",true},
                  {"queued_callbacks",0},{"terminal",QJsonValue::Null}};
    auto p = panel("active"); p["approved"] = true; p["incarnation"] = "A9"; p["snapshot"] = s;
    r["panels"] = QJsonObject{{"A",p},{"B",panel()}}; r["active"] = 1; r["admitted"] = 9;
    return r;
}
QByteArray encode(const QJsonObject &r) { return QJsonDocument(r).toJson(QJsonDocument::Compact) + '\n'; }
void framing() {
    auto bytes = encode(record());
    for (int split = 0; split <= bytes.size(); ++split) {
        Frames f; int count = 0;
        auto accept = [&](const QJsonObject &r) { check(r == record()); ++count; };
        f.feed(bytes.left(split),accept); f.feed(bytes.mid(split),accept); f.eof(); check(count == 1);
    }
    Frames f; int count = 0;
    f.feed(bytes + bytes,[&](auto) { ++count; }); check(count == 2);
    Frames partial; partial.feed(bytes.left(5),[](auto) {}); rejects([&] { partial.eof(); });
}
void malformed() {
    for (auto bytes : {QByteArray("{}\n"), QByteArray("[]\n"), QByteArray("garbage\n"), QByteArray("{\"v\":NaN}\n")}) {
        Frames f; rejects([&] { f.feed(bytes,[](auto) {}); });
    }
    auto bytes = encode(record());
    bytes.insert(1,"\"v\":1,"); Frames duplicate;
    rejects([&] { duplicate.feed(bytes,[](auto) {}); });
    bytes = encode(record()); bytes.replace("\"phase\":\"waiting\"", "\"phase\":\"waiting\",\"ph\\u0061se\":\"waiting\"");
    Frames nested; rejects([&] { nested.feed(bytes,[](auto) {}); });
    Frames oversized; rejects([&] { oversized.feed(QByteArray(lineLimit + 1,' '),[](auto) {}); });
    Frames total; rejects([&] { total.feed(QByteArray(outputLimit + 1,' '),[](auto) {}); });
}
void schema() {
    for (auto field : {"seq","ack","elapsed_ms","active","admitted","v"}) {
        auto r = record(); r[field] = true; Session s; rejects([&] { s.observe(r); });
    }
    auto r = record(); r["extra"] = 0; Session s; rejects([&] { s.observe(r); });
    r = record(); r["error"] = "bad\nSEQ 0"; rejects([&] { s.observe(r); });
    r = record(); r.remove("stopped"); rejects([&] { s.observe(r); });
    r = activeRecord(); auto panels = r["panels"].toObject(); auto a = panels["A"].toObject();
    auto snap = a["snapshot"].toObject(); snap["source"] = "wss://r2.example/";
    a["snapshot"] = snap; panels["A"] = a; r["panels"] = panels;
    rejects([&] { s.observe(r); });
}
void ordering() {
    Session s; rejects([&] { s.sent("approve A\n"); });
    auto wrong = record(1); rejects([&] { s.observe(wrong); });
    s.observe(record()); rejects([&] { s.observe(record()); });
    rejects([&] { s.sent("next C\n"); });
    s.sent("reconnect A\n"); rejects([&] { s.sent("approve A\n"); });
    rejects([&] { s.observe(record(1,"ack",2)); });
    auto refused = record(1,"ack",1); refused["error"] = "Revoked";
    s.observe(refused); check(!s.pending && s.current["error"] == "Revoked");
    auto backwards = record(2,"timeout"); backwards["elapsed_ms"] = 0;
    rejects([&] { s.observe(backwards); });
}
void currentProjection() {
    Session s; s.observe(record()); s.sent("reconnect A\n"); s.observe(activeRecord());
    auto projected = statusText(s.current);
    check(projected == "STATUS BEGIN\nSEQ 1 READS 9 ACTIVE 1\nERROR none\nA active A9\nA SOURCE wss://r1.example/\nA REV 7 ID aaaaaaaaaaaa\nB waiting none\nB SOURCE none\nB REV 0 ID none\nSTATUS END");
    check(panelText(s.current["panels"].toObject()["A"].toObject()).contains(QString(64,'a')));
    s.sent("suspend A\n"); auto retired = record(2,"ack",2); retired["admitted"] = 9;
    auto panels = retired["panels"].toObject(); panels["A"] = panel("suspended"); retired["panels"] = panels;
    s.observe(retired); projected = statusText(s.current);
    check(projected.contains("A suspended none\nA SOURCE none\nA REV 0 ID none"));
    check(!projected.contains("aaaaaaaaaaaa"));
}
void staleDelivery() {
    Session s; s.observe(record()); s.sent("next A\n"); auto r = activeRecord();
    r["deliveries"] = QJsonArray{QJsonObject{{"slot","A"},{"incarnation","A8"},{"id",QString(64,'a')}}};
    rejects([&] { s.observe(r); });
    r["deliveries"] = QJsonArray{QJsonObject{{"slot","A"},{"incarnation","A9"},{"id",QString(64,'a')}}};
    s.observe(r); check(s.current == r);
}
void timeout() {
    Session s; s.observe(record()); s.sent("reconnect A\n"); s.observe(activeRecord());
    auto r = activeRecord(); r["seq"] = 2; r["ack"] = QJsonValue::Null; r["event"] = "timeout"; r["elapsed_ms"] = 5010;
    auto panels = r["panels"].toObject(); auto a = panels["A"].toObject(); a["phase"] = "timed_out";
    auto snap = a["snapshot"].toObject(); snap["pending_read"] = false; snap["terminal"] = "Timeout";
    a["snapshot"] = snap; panels["A"] = a; r["panels"] = panels;
    s.observe(r); check(statusText(s.current).contains("A timed_out A9")); check(!s.pending);
}
void shutdown() {
    Session s; s.observe(record()); check(s.requestStop()); check(!s.requestStop());
    rejects([&] { s.sent("next A\n"); }); s.sent("quit\n");
    check(!s.cleanExit(0,true,true)); s.observe(finalRecord());
    check(s.cleanExit(0,true,true)); check(!s.cleanExit(2,true,true));
    check(!s.cleanExit(0,false,true)); check(!s.cleanExit(0,true,false));
    rejects([&] { s.sent("quit\n"); }); rejects([&] { s.observe(finalRecord(2,2)); });
    s.fail(); check(!s.cleanExit(0,true,true));
}
void unsolicitedStop() {
    Session s; s.observe(record()); auto r = finalRecord(); r["ack"] = QJsonValue::Null; r["error"] = "InputEof";
    s.observe(r); check(s.failed && !s.cleanExit(0,true,true));
    Session crash; crash.observe(record()); check(!crash.cleanExit(0,true,true));
}
void stopWhilePending() {
    Session s; s.observe(record()); s.sent("approve A\n"); s.requestStop();
    s.observe(record(1,"ack",1)); s.sent("quit\n"); s.observe(finalRecord(2,2)); check(s.cleanExit(0,true,true));
}
QJsonObject timedRecord(int seq = 2) {
    auto r = activeRecord(); r["seq"] = seq; r["ack"] = QJsonValue::Null;
    r["event"] = "timeout"; r["elapsed_ms"] = 5010;
    auto panels = r["panels"].toObject(); auto a = panels["A"].toObject();
    a["phase"] = "timed_out"; auto snap = a["snapshot"].toObject();
    snap["pending_read"] = false; snap["terminal"] = "Timeout";
    a["snapshot"] = snap; panels["A"] = a; r["panels"] = panels; return r;
}
void deliver(Flow &f, const QJsonObject &r, qint64 completion, qint64 arrival = -1) {
    int calls = 0;
    f.feed(encode(r), [&] { return ++calls == 1 && arrival >= 0 ? arrival : completion; }, [](auto) {});
}
void admitted(Flow &f) {
    deliver(f, record(), 0); f.enqueue("reconnect A\n");
    check(f.next(10) == "reconnect A\n"); deliver(f, activeRecord(), 10);
}
void fragmentedIntent() {
    auto bytes = encode(timedRecord());
    for (int split = 1; split < bytes.size(); ++split) {
        Flow f; admitted(f);
        f.feed(bytes.left(split), [] { return 5000; }, [](auto) {});
        f.enqueue("next B\n");
        check(f.next(5010).isEmpty()); check(f.next(5011).isEmpty());
        f.feed(bytes.mid(split), [] { return 5020; }, [](auto) {});
        check(!f.session.failed); check(f.next(5020) == "next B\n");
        check(f.next(5021).isEmpty());
    }
    Flow complete; admitted(complete); deliver(complete, timedRecord(), 5000);
    complete.enqueue("next B\n"); check(complete.next(5010) == "next B\n");
}
void fragmentedStop() {
    auto bytes = encode(timedRecord());
    for (int split = 1; split < bytes.size(); ++split) {
        Flow f; admitted(f);
        f.feed(bytes.left(split), [] { return 5000; }, [](auto) {});
        f.enqueue("next B\n"); check(f.stop(5010)); check(!f.stop(5011));
        check(f.next(5011).isEmpty());
        f.feed(bytes.mid(split), [] { return 5020; }, [](auto) {});
        check(f.next(5020) == "quit\n"); check(f.next(5021).isEmpty());
        auto end = finalRecord(3,2); end["elapsed_ms"] = 5030;
        deliver(f,end,5030); check(f.next(5030).isEmpty()); check(f.finish(5030,0,true));
    }
}
void readyAckEdges() {
    for (bool timerFirst : {false,true}) for (int delta : {-1,0,1}) {
        const int t = 1000 + delta;
        Flow ready;
        if (timerFirst) check(ready.check(t) == (delta <= 0));
        if (delta > 0) rejects([&] { deliver(ready,record(),t); });
        else deliver(ready,record(),t);
        check(ready.check(t) == (delta <= 0)); check(ready.session.failed == (delta > 0));
        Flow ack; deliver(ack,record(),0); ack.enqueue("approve A\n");
        check(ack.next(10) == "approve A\n");
        if (timerFirst) check(ack.check(t + 10) == (delta <= 0));
        if (delta > 0) rejects([&] { deliver(ack,record(1,"ack",1),t + 10); });
        else deliver(ack,record(1,"ack",1),t + 10);
        check(ack.check(t + 10) == (delta <= 0)); check(ack.session.failed == (delta > 0));
    }
    // Read begins on time, parser callback completes late. Uses actual guard.
    Flow ready; rejects([&] { deliver(ready,record(),1001,999); }); check(ready.session.failed);
    Flow ack; deliver(ack,record(),0); ack.enqueue("approve A\n"); ack.next(10);
    rejects([&] { deliver(ack,record(1,"ack",1),1011,1009); }); check(ack.session.failed);
}
void pendingAckStop() {
    for (int delta : {-1,0,1}) {
        Flow f; deliver(f,record(),0); f.enqueue("approve A\n"); f.next(10);
        auto bytes = encode(record(1,"ack",1));
        f.feed(bytes.left(5), [] { return 1000; }, [](auto) {});
        f.stop(1005); check(f.next(1005).isEmpty());
        auto remainder = [&] { f.feed(bytes.mid(5), [=] { return 1010 + delta; }, [](auto) {}); };
        if (delta > 0) { rejects(remainder); check(f.session.failed); }
        else { remainder(); check(f.next(1010 + delta) == "quit\n");
            deliver(f,finalRecord(2,2),1020); check(f.finish(1020,0,true)); }
    }
}
void partialBound() {
    Flow f; admitted(f); auto bytes = encode(timedRecord());
    f.feed(bytes.left(1), [] { return 5000; }, [](auto) {});
    f.enqueue("next B\n"); check(f.next(5500).isEmpty());
    f.feed(bytes.mid(1,1), [] { return 5900; }, [](auto) {});
    check(f.check(6000)); check(!f.check(6001)); check(f.session.failed);
    // EOF and malformed suffix remain failures, without a timer callback.
    Flow truncated; admitted(truncated);
    truncated.feed(bytes.left(5), [] { return 5000; }, [](auto) {});
    truncated.stop(5010); check(!truncated.finish(5020,0,true)); check(truncated.session.failed);
    Flow malformed; admitted(malformed);
    malformed.feed(bytes.left(5), [] { return 5000; }, [](auto) {});
    rejects([&] { malformed.feed("bad\n", [] { return 5010; }, [](auto) {}); });
    check(malformed.session.failed); check(!malformed.finish(5020,0,true));
    Flow stopped; admitted(stopped); stopped.stop(5000); stopped.next(5000);
    check(!stopped.stop(8999)); check(!stopped.check(9001)); check(stopped.stopExpired(9001));
}
void stopFinishEdges() {
    for (bool timerFirst : {false,true}) for (int delta : {-1,0,1}) {
        const int t = 4010 + delta;
        Flow final; deliver(final,record(),0); final.stop(10); final.next(10);
        if (timerFirst) check(final.check(t) == (delta <= 0));
        if (delta > 0) rejects([&] { deliver(final,finalRecord(),t); });
        else deliver(final,finalRecord(),t);
        check(final.finish(t,0,true) == (delta <= 0));
        Flow exit; deliver(exit,record(),0); exit.stop(10); exit.next(10);
        deliver(exit,finalRecord(),11);
        if (timerFirst) check(exit.check(t) == (delta <= 0));
        check(exit.finish(t,0,true) == (delta <= 0));
        check(exit.session.failed == (delta > 0));
    }
    // Child finished in budget; deferred application exit is observed too late.
    Flow deferred; deliver(deferred,record(),0); deferred.stop(10); deferred.next(10);
    deliver(deferred,finalRecord(),11); check(deferred.finish(12,0,true));
    check(!deferred.finish(4011,0,true));
    Flow parsedLate; deliver(parsedLate,record(),0); parsedLate.stop(10); parsedLate.next(10);
    rejects([&] { deliver(parsedLate,finalRecord(),4011,4009); });
    check(!parsedLate.finish(4011,0,true));
}

void approvalExpiry() {
    auto expired = record(1,"expired");
    expired["elapsed_ms"] = 1000;
    expired["panels"] = QJsonObject{{"A",panel("expired")},{"B",panel()}};
    Session valid; valid.observe(record()); valid.observe(expired);
    check(statusText(expired).contains("A expired none"));
    for (const auto &field : {QString("approved"),QString("incarnation"),QString("snapshot")}) {
        auto bad=expired; auto panels=bad["panels"].toObject();auto a=panels["A"].toObject();
        if (field=="approved") a[field]=true;
        else if (field=="incarnation") a[field]="A1";
        else a[field]=activeRecord()["panels"].toObject()["A"].toObject()["snapshot"];
        panels["A"]=a;bad["panels"]=panels;
        Session rejected;rejected.observe(record());rejects([&]{rejected.observe(bad);});
    }
    auto bad=expired;bad["ack"]=1;Session ack;ack.observe(record());rejects([&]{ack.observe(bad);});
    bad=record(1,"expired");Session noExpiry;noExpiry.observe(record());rejects([&]{noExpiry.observe(bad);});
}

}
int main() {
    std::vector<std::pair<const char *,std::function<void()>>> tests = {
        {"framing",framing},{"malformed",malformed},{"schema",schema},{"ordering",ordering},
        {"current_projection",currentProjection},{"stale_delivery",staleDelivery},{"timeout",timeout},{"approval_expiry",approvalExpiry},
        {"shutdown",shutdown},{"unsolicited_stop",unsolicitedStop},{"stop_while_pending",stopWhilePending},
        {"fragmented_intent",fragmentedIntent},{"fragmented_stop",fragmentedStop},
        {"ready_ack_edges",readyAckEdges},{"pending_ack_stop",pendingAckStop},
        {"partial_bound",partialBound},{"stop_finish_edges",stopFinishEdges}};
    int failures = 0;
    for (const auto &test : tests) {
        try { test.second(); std::printf("PASS %s\n",test.first); }
        catch (const std::exception &e) { ++failures; std::fprintf(stderr,"FAIL %s: %s\n",test.first,e.what()); }
    }
    std::printf("%zu selected, %d failed\n",tests.size(),failures);
    return failures ? 1 : 0;
}
