// The bay IEDs and their GOOSE datasets. Keep in step with ../scl/generate.py.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace mg {

struct Bay {
    const char* name;
    std::vector<std::string> tags;            // switches; for incomer bays the first is the incomer
    std::vector<std::string> subscriptions;   // publishers, in LGOS instance order
    uint16_t appId;                           // 0 when the bay publishes nothing
    uint8_t mac;                              // last octet of 01:0C:CD:01:00:xx
    std::string layout;                       // dataset members: D double position, B boolean
    std::vector<std::string> members;         // member names used by the observer
    int iecBase;                              // IEC 104 information object address base
    std::vector<std::string> signals;         // extra Status report signals (GGIO1 Ind5 onwards)
};

inline const std::vector<Bay>& bays()
{
    static const std::vector<Bay> all = {
        {"UTILITY", {"Q1"}, {}, 0x1013, 0x13, "DBBB", {"pos", "path", "lockout", "pending"}, 300},
        {"MOTOR", {"Q1-1", "Q1-2"}, {"UTILITY"}, 0x1014, 0x14, "DDBB", {"pos", "pos2", "drive1", "drive2"}, 400},
        {"TRANSFORMER", {"Q3", "Q1-3"}, {"MICRO_IN", "UTILITY", "BUSPROT"}, 0x1011, 0x11, "DBBB",
         {"pos", "path", "lockout", "pending"}, 100},
        {"MICRO_IN", {"Q2-1", "NE1"}, {"TRANSFORMER", "MOTOR", "BESS", "DER", "GENSET", "BUSPROT"}, 0x1012, 0x12, "DBBBD",
         {"pos", "path", "lockout", "pending", "earth"}, 200},
        {"BESS", {"Q2D"}, {"UTILITY", "MICRO_IN", "DER", "GENSET", "BUSPROT"}, 0x1015, 0x15, "DBBBB",
         {"pos", "forming", "reserve", "ready", "pending"}, 500},
        {"DER", {"Q2A", "Q2B", "Q2C"}, {"MOTOR", "MICRO_IN", "BESS", "GENSET", "BUSPROT"}, 0x1016, 0x16, "DDDBB",
         {"pos", "pos2", "pos3", "mg", "pending"}, 600},
        {"GENSET", {"Q2E"}, {"UTILITY", "MICRO_IN", "BESS", "DER", "BUSPROT"}, 0x1017, 0x17, "DBBBB",
         {"pos", "ready", "forming", "fuel", "pending"}, 700},
        // The load bays subscribe only.
        {"FLEX", {"Q2", "Q3-1", "Q3-5"}, {"TRANSFORMER", "MICRO_IN", "GENSET", "BUSPROT"}, 0, 0, "", {}, 800},
        {"ESSENTIAL", {"Q3-2", "Q3-3"}, {"TRANSFORMER", "MICRO_IN", "BESS", "BUSPROT"}, 0, 0, "", {}, 900, {"ups", "upslow"}},
        // Bus protection owns no breakers. Its trips travel as GOOSE.
        {"BUSPROT", {}, {}, 0x1018, 0x18, "BB", {"load", "micro"}, 1100, {"trip_load", "trip_micro"}},
        {"FACILITIES", {"Q1A", "Q3-4"}, {"BUSPROT"}, 0, 0, "", {}, 1000},
    };
    return all;
}

inline const Bay* findBay(const std::string& name)
{
    for (const auto& bay : bays())
        if (name == bay.name) return &bay;
    return nullptr;
}

}
