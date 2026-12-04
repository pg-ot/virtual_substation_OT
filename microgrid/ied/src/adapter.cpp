// Station-side MMS client used by the Python supervisor. Line protocol:
//   in : OP <id> <ied> <1|2> <0|1>        select-before-operate switch 1 or 2
//   out: UP <ied> | DOWN <ied> | RPT <ied> key=value ... | RES <id> ok|fail <text>
#include "mms_client.hpp"
#include <iostream>

namespace {

using mg::Server;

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

void operate(Server& server, std::string id, std::string index, bool close)
{
    const auto reply = [&](const std::string& text) { mg::say("RES " + id + ' ' + text); };
    if (!server.up) return reply("fail IED not connected");
    const std::string reference = server.name + "LD0/CSWI" + index + ".Pos";
    const auto failure = mg::selectOperate(server.connection, reference, close, "supervisor", 2);
    reply(failure.empty() ? "ok" : "fail " + failure);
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
