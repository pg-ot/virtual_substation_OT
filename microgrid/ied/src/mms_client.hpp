// MMS association with one bay IED and its buffered Status report, shared by the
// supervisor's adapter and the IEC 104 gateway.
#pragma once
#include "bays.hpp"
#include "common.hpp"
#include <atomic>
#include <condition_variable>
#include <memory>
#include "iec61850_client.h"

namespace mg {

inline std::string addCause(int value)
{
    switch (value) {
    case ADD_CAUSE_BLOCKED_BY_INTERLOCKING: return "blocked by interlock";
    case ADD_CAUSE_COMMAND_ALREADY_IN_EXECUTION: return "command already in execution";
    case ADD_CAUSE_BLOCKED_BY_PROCESS: return "blocked by process";
    case ADD_CAUSE_TIME_LIMIT_OVER: return "no position feedback";
    case ADD_CAUSE_OBJECT_NOT_SELECTED: return "object not selected";
    case ADD_CAUSE_OBJECT_ALREADY_SELECTED: return "object already selected";
    default: return "additional cause " + std::to_string(value);
    }
}

struct ControlTermination {
    std::mutex mutex;
    std::condition_variable changed;
    bool done = false;
    int error = 0;
    int cause = 0;
};

inline void onControlTermination(void* context, ControlObjectClient control)
{
    auto& result = *static_cast<ControlTermination*>(context);
    const auto last = ControlObjectClient_getLastApplError(control);
    std::lock_guard<std::mutex> lock(result.mutex);
    result.done = true;
    result.error = last.error;
    result.cause = last.addCause;
    result.changed.notify_all();
}

// Select-with-value then operate a CSWI<N>.Pos control over MMS, blocking for the
// command termination. origin/originCategory are carried in the MMS Oper.origin
// field (IEC 61850-7-2 originator category). Returns an empty string on success,
// or a short failure reason.
inline std::string selectOperate(IedConnection connection, const std::string& reference, bool close,
    const char* origin, int originCategory, int timeoutSeconds = 6)
{
    auto control = ControlObjectClient_create(reference.c_str(), connection);
    if (!control) return "control object unavailable";
    ControlTermination result;
    ControlObjectClient_setCommandTerminationHandler(control, onControlTermination, &result);
    ControlObjectClient_setOrigin(control, origin, originCategory);
    auto value = MmsValue_newBoolean(close);
    const bool sent = ControlObjectClient_selectWithValue(control, value) && ControlObjectClient_operate(control, value, 0);
    MmsValue_delete(value);
    if (!sent) {
        const int cause = ControlObjectClient_getLastApplError(control).addCause;
        ControlObjectClient_destroy(control);
        return addCause(cause);
    }
    std::string text = "no command termination";
    {
        std::unique_lock<std::mutex> lock(result.mutex);
        if (result.changed.wait_for(lock, std::chrono::seconds(timeoutSeconds), [&] { return result.done; }))
            text = result.error == 0 && result.cause == ADD_CAUSE_UNKNOWN ? "" : addCause(result.cause);
    }
    ControlObjectClient_destroy(control);
    return text;
}

struct Server {
    std::string name;
    std::string host;
    int port = 0;
    std::string instance;                // report control block instance, "01".."03"
    IedConnection connection = nullptr;
    std::atomic<bool> up{false};
};

struct Point {
    bool present = false;
    int value = 0;                       // boolean 0/1, or Dbpos 0..3
    bool good = false;
    uint64_t timeMs = 0;
};

inline Point readPoint(MmsValue* point)
{
    Point result;
    if (!point || MmsValue_getType(point) != MMS_STRUCTURE || MmsValue_getArraySize(point) < 3) return result;
    auto value = MmsValue_getElement(point, 0);
    auto quality = MmsValue_getElement(point, 1);
    auto time = MmsValue_getElement(point, 2);
    if (!value || !quality || MmsValue_getType(quality) != MMS_BIT_STRING) return result;
    if (MmsValue_getType(value) == MMS_BOOLEAN) result.value = MmsValue_getBoolean(value) ? 1 : 0;
    else if (MmsValue_getType(value) == MMS_BIT_STRING) result.value = static_cast<int>(Dbpos_fromMmsValue(value));
    else return result;
    result.good = Quality_fromMmsValue(quality) == QUALITY_VALIDITY_GOOD;
    if (time && MmsValue_getType(time) == MMS_UTC_TIME) result.timeMs = MmsValue_getUtcTimeInMs(time);
    result.present = true;
    return result;
}

// Names the members of a Status report: N switch positions, N close permissives,
// four common signals, any bay signals, then one supervision flag per subscription. Adds "peer",
// true only when every subscription is valid.
struct Member {
    std::string key;
    Point point;
};

inline std::vector<Member> readStatus(const Bay& bay, MmsValue* values)
{
    std::vector<Member> result;
    const size_t switches = bay.tags.size();
    const size_t subscriptions = bay.subscriptions.size();
    if (!values || MmsValue_getArraySize(values) != 2 * switches + 4 + bay.signals.size() + subscriptions) return result;
    std::vector<std::string> keys;
    for (size_t i = 1; i <= switches; ++i) keys.push_back("sw" + std::to_string(i));
    for (size_t i = 1; i <= switches; ++i) keys.push_back("ena" + std::to_string(i));
    for (const auto key : {"path", "lockout", "loadlive", "pending"}) keys.push_back(key);
    for (const auto& signal : bay.signals) keys.push_back(signal);
    for (size_t i = 1; i <= subscriptions; ++i) keys.push_back("peer" + std::to_string(i));
    Point all{true, 1, true, 0};
    for (size_t i = 0; i < keys.size(); ++i) {
        const auto point = readPoint(MmsValue_getElement(values, static_cast<int>(i)));
        if (keys[i].rfind("peer", 0) == 0) {
            all.value = all.value && point.present && point.value;
            all.good = all.good && point.good;
            all.timeMs = std::max(all.timeMs, point.timeMs);
        }
        result.push_back({keys[i], point});
    }
    if (!subscriptions && !result.empty()) all.timeMs = result.front().point.timeMs;
    result.push_back({"peer", all});
    return result;
}

inline bool parseServer(const std::string& argument, Server& server)
{
    const auto equals = argument.find('=');
    if (equals == std::string::npos || !splitAddress(argument.substr(equals + 1), server.host, server.port))
        return false;
    server.name = argument.substr(0, equals);
    return true;
}

inline void prepare(Server& server)
{
    server.connection = IedConnection_create();
    IedConnection_setConnectTimeout(server.connection, 500);
    IedConnection_setRequestTimeout(server.connection, 2000);
}

inline bool connectWithReports(Server& server, ReportCallbackFunction onReport)
{
    IedClientError error{};
    IedConnection_connect(server.connection, &error, server.host.c_str(), server.port);
    if (error != IED_ERROR_OK) return false;
    const std::string reference = server.name + "LD0/LLN0.BR.brcbStatus" + server.instance;
    auto block = IedConnection_getRCBValues(server.connection, &error, reference.c_str(), nullptr);
    if (error != IED_ERROR_OK || !block) {
        say("WARN " + server.name + " report block unavailable");
        IedConnection_close(server.connection);
        return false;
    }
    IedConnection_installReportHandler(server.connection, reference.c_str(),
        ClientReportControlBlock_getRptId(block), onReport, &server);
    // A fresh general interrogation reconciles state; buffered history is purged.
    ClientReportControlBlock_setPurgeBuf(block, true);
    IedConnection_setRCBValues(server.connection, &error, block, RCB_ELEMENT_PURGE_BUF, true);
    ClientReportControlBlock_setRptEna(block, true);
    IedConnection_setRCBValues(server.connection, &error, block, RCB_ELEMENT_RPT_ENA, true);
    const bool enabled = error == IED_ERROR_OK;
    if (enabled) {
        ClientReportControlBlock_setGI(block, true);
        IedConnection_setRCBValues(server.connection, &error, block, RCB_ELEMENT_GI, true);
    }
    ClientReportControlBlock_destroy(block);
    if (!enabled) {
        say("WARN " + server.name + " report enable failed");
        IedConnection_close(server.connection);
    }
    return enabled;
}

// Keeps every association up. Calls changed(server) after each transition.
template <class Changed>
void maintain(std::vector<std::unique_ptr<Server>>& servers, ReportCallbackFunction onReport, Changed changed)
{
    for (auto& server : servers) {
        if (server->up && IedConnection_getState(server->connection) != IED_STATE_CONNECTED) {
            server->up = false;
            IedConnection_close(server->connection);
            changed(*server);
        }
        if (!server->up && connectWithReports(*server, onReport)) {
            server->up = true;
            changed(*server);
        }
    }
}

}
