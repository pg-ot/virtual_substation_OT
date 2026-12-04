// Control centre: an IEC 60870-5-104 controlling station that connects, starts
// data transfer, interrogates and prints what it receives.
//   stdin : gi | command <ioa> <0|1> | dselect <ioa> <0|1> | doperate <ioa> <0|1> | quit
//           command sends a single command (always refused: the switches are double
//           point). dselect/doperate send the select-before-operate double command a
//           switch position expects, for the remote-operate policy challenges.
//   stdout: CONNECTED | DISCONNECTED | POINT ioa=.. value=.. good=.. cause=.. | REPLY type=.. cause=.. negative=..
#include "common.hpp"
#include <atomic>
#include <iostream>
#include "cs104_connection.h"

namespace {

std::atomic<bool> connected{false};

void onConnection(void*, CS104_Connection connection, CS104_ConnectionEvent event)
{
    if (event == CS104_CONNECTION_OPENED) CS104_Connection_sendStartDT(connection);
    else if (event == CS104_CONNECTION_STARTDT_CON_RECEIVED) {
        connected = true;
        mg::say("CONNECTED");
        CS104_Connection_sendInterrogationCommand(connection, CS101_COT_ACTIVATION, 1, IEC60870_QOI_STATION);
    } else if (event == CS104_CONNECTION_CLOSED || event == CS104_CONNECTION_FAILED) {
        if (connected.exchange(false)) mg::say("DISCONNECTED");
    }
}

bool onAsdu(void*, int, CS101_ASDU asdu)
{
    const auto type = CS101_ASDU_getTypeID(asdu);
    const auto cause = CS101_ASDU_getCOT(asdu);
    if (type != M_SP_NA_1 && type != M_SP_TB_1 && type != M_DP_NA_1 && type != M_DP_TB_1) {
        mg::say("REPLY type=" + std::to_string(type) + " cause=" + std::to_string(cause) +
            " negative=" + std::to_string(CS101_ASDU_isNegative(asdu)));
        return true;
    }
    for (int i = 0; i < CS101_ASDU_getNumberOfElements(asdu); ++i) {
        auto object = CS101_ASDU_getElement(asdu, i);
        if (!object) continue;
        int value;
        QualityDescriptor quality;
        if (type == M_SP_NA_1 || type == M_SP_TB_1) {
            auto point = reinterpret_cast<SinglePointInformation>(object);
            value = SinglePointInformation_getValue(point);
            quality = SinglePointInformation_getQuality(point);
        } else {
            auto point = reinterpret_cast<DoublePointInformation>(object);
            value = DoublePointInformation_getValue(point);
            quality = DoublePointInformation_getQuality(point);
        }
        mg::say("POINT ioa=" + std::to_string(InformationObject_getObjectAddress(object)) + " value=" +
            std::to_string(value) + " good=" + std::to_string(quality == IEC60870_QUALITY_GOOD) +
            " cause=" + std::to_string(cause));
        InformationObject_destroy(object);
    }
    return true;
}

}

int main(int argc, char** argv)
{
    std::string host;
    int port = 0;
    if (argc != 2 || !mg::splitAddress(argv[1], host, port)) {
        std::cerr << "Usage: mg-control104 HOST:PORT\n";
        return 2;
    }
    auto connection = CS104_Connection_create(host.c_str(), port);
    CS104_Connection_setConnectionHandler(connection, onConnection, nullptr);
    CS104_Connection_setASDUReceivedHandler(connection, onAsdu, nullptr);
    std::atomic<bool> running{true};
    std::mutex mutex;
    std::thread console([&] {
        for (std::string line; std::getline(std::cin, line);) {
            const auto parts = mg::words(line);
            if (parts.empty()) continue;
            if (parts[0] == "quit") break;
            std::lock_guard<std::mutex> lock(mutex);
            if (!connected) {
                mg::say("REPLY not connected");
            } else if (parts[0] == "gi") {
                CS104_Connection_sendInterrogationCommand(connection, CS101_COT_ACTIVATION, 1, IEC60870_QOI_STATION);
            } else if (parts[0] == "command" && parts.size() == 3) {
                auto command = reinterpret_cast<InformationObject>(
                    SingleCommand_create(nullptr, std::atoi(parts[1].c_str()), parts[2] == "1", false, 0));
                CS104_Connection_sendProcessCommandEx(connection, CS101_COT_ACTIVATION, 1, command);
                InformationObject_destroy(command);
            } else if ((parts[0] == "dselect" || parts[0] == "doperate") && parts.size() == 3) {
                const int ioa = std::atoi(parts[1].c_str());
                const int state = parts[2] == "1" ? 2 : 1;        // Dbpos: 2 close/on, 1 open/off
                auto command = reinterpret_cast<InformationObject>(
                    DoubleCommand_create(nullptr, ioa, state, parts[0] == "dselect", 0));
                CS104_Connection_sendProcessCommandEx(connection, CS101_COT_ACTIVATION, 1, command);
                InformationObject_destroy(command);
            }
        }
        running = false;
    });
    console.detach();
    while (running) {
        if (!connected) {
            std::lock_guard<std::mutex> lock(mutex);
            CS104_Connection_close(connection);
            if (CS104_Connection_connect(connection)) {
                for (int i = 0; i < 100 && !connected; ++i) mg::sleepMs(20);
            }
        }
        mg::sleepMs(300);
    }
    CS104_Connection_destroy(connection);
    std::fflush(stdout);
    std::_Exit(0);
}
