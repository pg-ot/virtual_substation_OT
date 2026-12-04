// Station-side MMS client used by the Python supervisor. Line protocol:
//   in : OP <id> <ied> <1|2> <0|1>        select-before-operate switch 1 or 2
//   out: UP <ied> | DOWN <ied> | RPT <ied> key=value ... | RES <id> ok|fail <text>
#include "mms_client.hpp"
#include <condition_variable>
#include <iostream>

namespace {

using mg::Server;

std::string addCause(int value)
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

void onReport(void* context, ClientReport report)
{
    const auto& server = *static_cast<Server*>(context);
    const auto* bay = mg::findBay(server.name);
    if (!bay) return;
    const auto members = mg::readStatus(*bay, ClientReport_getDataSetValues(report));
    if (members.empty()) return;
    std::string line = "RPT " + server.name;
    for (const auto& member : members) {
        const auto& point = member.point;
        line += ' ' + member.key + '=' + (!point.present ? "?" : std::to_string(point.value) + (point.good ? "" : "!"));
    }
    mg::say(line);
}

struct Termination {
    std::mutex mutex;
    std::condition_variable changed;
    bool done = false;
    int error = 0;
    int cause = 0;
};

void onTermination(void* context, ControlObjectClient control)
{
    auto& result = *static_cast<Termination*>(context);
    const auto last = ControlObjectClient_getLastApplError(control);
    std::lock_guard<std::mutex> lock(result.mutex);
    result.done = true;
    result.error = last.error;
    result.cause = last.addCause;
    result.changed.notify_all();
}

void operate(Server& server, std::string id, std::string index, bool close)
{
    const auto reply = [&](const std::string& text) { mg::say("RES " + id + ' ' + text); };
    if (!server.up) return reply("fail IED not connected");
    const std::string reference = server.name + "LD0/CSWI" + index + ".Pos";
    auto control = ControlObjectClient_create(reference.c_str(), server.connection);
    if (!control) return reply("fail control object unavailable");
    auto result = std::make_shared<Termination>();
    ControlObjectClient_setCommandTerminationHandler(control, onTermination, result.get());
    ControlObjectClient_setOrigin(control, "supervisor", 2);
    auto value = MmsValue_newBoolean(close);
    bool sent = ControlObjectClient_selectWithValue(control, value) && ControlObjectClient_operate(control, value, 0);
    MmsValue_delete(value);
    if (!sent) {
        const int cause = ControlObjectClient_getLastApplError(control).addCause;
        ControlObjectClient_destroy(control);
        return reply("fail " + addCause(cause));
    }
    std::string text = "fail no command termination";
    {
        std::unique_lock<std::mutex> lock(result->mutex);
        if (result->changed.wait_for(lock, std::chrono::seconds(6), [&] { return result->done; }))
            text = result->error == 0 && result->cause == ADD_CAUSE_UNKNOWN ? "ok" : "fail " + addCause(result->cause);
    }
    ControlObjectClient_destroy(control);
    reply(text);
}

}

int main(int argc, char** argv)
{
    std::string instance = "01";
    std::vector<std::unique_ptr<Server>> servers;
    for (int i = 1; i < argc; ++i) {
        const std::string argument = argv[i];
        if (argument == "--instance" && i + 1 < argc) {
            instance = argv[++i];
            continue;
        }
        auto server = std::make_unique<Server>();
        if (!mg::parseServer(argument, *server)) {
            std::cerr << "Usage: mg-adapter [--instance 01|02] IEDNAME=HOST:PORT ...\n";
            return 2;
        }
        servers.push_back(std::move(server));
    }
    for (auto& server : servers) {
        server->instance = instance;
        mg::prepare(*server);
    }
    std::thread([&servers] {
        while (true) {
            mg::maintain(servers, onReport, [](Server& server) {
                mg::say(std::string(server.up ? "UP " : "DOWN ") + server.name);
            });
            mg::sleepMs(300);
        }
    }).detach();

    for (std::string line; std::getline(std::cin, line);) {
        const auto parts = mg::words(line);
        if (!parts.empty() && parts[0] == "QUIT") break;
        if (parts.size() != 5 || parts[0] != "OP" || (parts[3] != "1" && parts[3] != "2" && parts[3] != "3")) continue;
        Server* target = nullptr;
        for (auto& server : servers)
            if (server->name == parts[2]) target = server.get();
        if (!target) {
            mg::say("RES " + parts[1] + " fail unknown IED");
            continue;
        }
        std::thread(operate, std::ref(*target), parts[1], parts[3], parts[4] == "1").detach();
    }
    std::fflush(stdout);
    std::_Exit(0);
}
