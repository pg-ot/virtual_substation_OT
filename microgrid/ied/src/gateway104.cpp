// Station gateway: an MMS client of the bay IEDs and an IEC 60870-5-104
// controlled station. Monitoring only: every command is refused.
// Common address 1. IOA = bay base (bays.hpp) + offset:
//   0..2   switch positions (double point)      10..12 close permitted
//   20 source path  21 lockout  22 load bus live  23 close pending
//   24 all GOOSE subscriptions valid            29 MMS association up
//   25 UPS on battery  26 UPS charge low (ESSENTIAL)
//   27 load bus trip   28 microgrid bus trip (BUSPROT)
//   30..   each subscription
#include "mms_client.hpp"
#include <csignal>
#include <iostream>
#include "cs104_slave.h"
#include "hal_time.h"

namespace {

constexpr int commonAddress = 1;
constexpr int associationOffset = 29;

volatile std::sig_atomic_t running = 1;
void stop(int) { running = 0; }

struct Station {
    std::mutex mutex;
    CS104_Slave slave = CS104_Slave_create(2048, 1024);
    std::map<int, mg::Point> points;                       // by information object address
} station;

bool isDouble(int address) { return address % 100 < 10; }

int offsetOf(const std::string& key)
{
    const auto numbered = [&](const char* prefix, int start) {
        const std::string text(prefix);
        return key.size() > text.size() && key.rfind(text, 0) == 0 ? start + std::stoi(key.substr(text.size())) - 1 : -1;
    };
    if (key == "path") return 20;
    if (key == "lockout") return 21;
    if (key == "loadlive") return 22;
    if (key == "pending") return 23;
    if (key == "peer") return 24;
    if (key == "ups") return 25;
    if (key == "upslow") return 26;
    if (key == "trip_load") return 27;
    if (key == "trip_micro") return 28;
    if (numbered("sw", 0) >= 0) return numbered("sw", 0);
    if (numbered("ena", 10) >= 0) return numbered("ena", 10);
    return numbered("peer", 30);
}

InformationObject makeObject(int address, const mg::Point& point, bool timed)
{
    const QualityDescriptor quality = point.present && point.good ? IEC60870_QUALITY_GOOD : IEC60870_QUALITY_INVALID;
    sCP56Time2a time{};
    CP56Time2a_createFromMsTimestamp(&time, point.timeMs ? point.timeMs : Hal_getTimeInMs());
    CP56Time2a_setInvalid(&time, point.timeMs == 0);
    if (isDouble(address)) {
        // Dbpos and the IEC 104 double point use the same four values.
        const auto value = static_cast<DoublePointValue>(point.present ? point.value : IEC60870_DOUBLE_POINT_INDETERMINATE);
        return timed
            ? reinterpret_cast<InformationObject>(DoublePointWithCP56Time2a_create(nullptr, address, value, quality, &time))
            : reinterpret_cast<InformationObject>(DoublePointInformation_create(nullptr, address, value, quality));
    }
    return timed
        ? reinterpret_cast<InformationObject>(SinglePointWithCP56Time2a_create(nullptr, address, point.value != 0, quality, &time))
        : reinterpret_cast<InformationObject>(SinglePointInformation_create(nullptr, address, point.value != 0, quality));
}

// connection == nullptr queues a spontaneous event for the control centre.
void send(IMasterConnection connection, CS101_CauseOfTransmission cause, int originator, int address,
    const mg::Point& point, bool timed)
{
    auto parameters = CS104_Slave_getAppLayerParameters(station.slave);
    auto asdu = CS101_ASDU_create(parameters, false, cause, originator, commonAddress, false, false);
    auto object = makeObject(address, point, timed);
    if (CS101_ASDU_addInformationObject(asdu, object)) {
        if (connection) IMasterConnection_sendASDU(connection, asdu);
        else CS104_Slave_enqueueASDU(station.slave, asdu);
    }
    InformationObject_destroy(object);
    CS101_ASDU_destroy(asdu);
}

void update(int address, const mg::Point& next)
{
    const bool known = station.points.count(address) != 0;
    auto& current = station.points[address];
    const bool changed = !known || current.present != next.present || current.value != next.value || current.good != next.good;
    current = next;
    if (changed) send(nullptr, CS101_COT_SPONTANEOUS, 0, address, next, true);
}

void onReport(void* context, ClientReport report)
{
    const auto& server = *static_cast<mg::Server*>(context);
    const auto* bay = mg::findBay(server.name);
    if (!bay) return;
    const auto members = mg::readStatus(*bay, ClientReport_getDataSetValues(report));
    std::lock_guard<std::mutex> lock(station.mutex);
    for (const auto& member : members)
        if (member.point.present) update(bay->iecBase + offsetOf(member.key), member.point);
}

void associationChanged(mg::Server& server)
{
    const auto* bay = mg::findBay(server.name);
    std::lock_guard<std::mutex> lock(station.mutex);
    const bool up = server.up;
    mg::say(std::string(up ? "UP " : "DOWN ") + server.name);
    update(bay->iecBase + associationOffset, {true, up ? 1 : 0, true, Hal_getTimeInMs()});
    if (up) return;
    std::vector<std::pair<int, mg::Point>> stale;
    for (const auto& entry : station.points)
        if (entry.first >= bay->iecBase && entry.first < bay->iecBase + 100 &&
            entry.first != bay->iecBase + associationOffset) stale.push_back(entry);
    for (auto& entry : stale) {
        entry.second.good = false;
        entry.second.timeMs = Hal_getTimeInMs();
        update(entry.first, entry.second);
    }
}

bool interrogate(void*, IMasterConnection connection, CS101_ASDU request, uint8_t qualifier)
{
    if (qualifier != IEC60870_QOI_STATION || CS101_ASDU_getCA(request) != commonAddress) {
        IMasterConnection_sendACT_CON(connection, request, true);
        return true;
    }
    IMasterConnection_sendACT_CON(connection, request, false);
    {
        std::lock_guard<std::mutex> lock(station.mutex);
        for (const auto& entry : station.points)
            send(connection, CS101_COT_INTERROGATED_BY_STATION, CS101_ASDU_getOA(request),
                entry.first, entry.second, false);
    }
    IMasterConnection_sendACT_TERM(connection, request);
    mg::say("INTERROGATION answered");
    return true;
}

bool refuse(void*, IMasterConnection connection, CS101_ASDU request)
{
    mg::say("REFUSED type " + std::to_string(CS101_ASDU_getTypeID(request)) + ": monitoring only");
    CS101_ASDU_setCOT(request, CS101_COT_ACTIVATION_CON);
    CS101_ASDU_setNegative(request, true);
    IMasterConnection_sendASDU(connection, request);
    return true;
}

}

int main(int argc, char** argv)
{
    std::string bind = "127.0.0.1";
    int port = 2404;
    std::vector<std::unique_ptr<mg::Server>> servers;
    for (int i = 1; i < argc; ++i) {
        const std::string argument = argv[i];
        if (argument == "--bind" && i + 1 < argc) bind = argv[++i];
        else if (argument == "--port" && i + 1 < argc) port = std::atoi(argv[++i]);
        else {
            auto server = std::make_unique<mg::Server>();
            if (!mg::parseServer(argument, *server) || !mg::findBay(server->name)) {
                std::cerr << "Usage: mg-gateway104 [--bind ADDR] [--port N] IEDNAME=HOST:PORT ...\n";
                return 2;
            }
            server->instance = "03";
            mg::prepare(*server);
            servers.push_back(std::move(server));
        }
    }
    std::signal(SIGINT, stop);
    std::signal(SIGTERM, stop);
    CS104_Slave_setLocalAddress(station.slave, bind.c_str());
    CS104_Slave_setLocalPort(station.slave, port);
    CS104_Slave_setServerMode(station.slave, CS104_MODE_SINGLE_REDUNDANCY_GROUP);
    CS104_Slave_setInterrogationHandler(station.slave, interrogate, nullptr);
    CS104_Slave_setASDUHandler(station.slave, refuse, nullptr);
    CS104_Slave_start(station.slave);
    if (!CS104_Slave_isRunning(station.slave)) {
        std::cerr << "IEC 104 server failed to start on " << bind << ':' << port << std::endl;
        return 1;
    }
    mg::say("READY gateway " + bind + ':' + std::to_string(port));
    std::thread([] {
        for (std::string line; std::getline(std::cin, line);)
            if (line == "quit") break;
        running = 0;
    }).detach();
    while (running) {
        mg::maintain(servers, onReport, associationChanged);
        mg::sleepMs(100);
    }
    std::fflush(stdout);
    std::_Exit(0);
}
