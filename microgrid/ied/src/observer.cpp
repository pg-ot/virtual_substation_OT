// Passive second subscriber to both peer datasets. Prints a line only when the
// published content changes or a stream expires, so retransmissions are silent.
#include "common.hpp"
#include "peer.hpp"
#include <iostream>

int main(int argc, char** argv)
{
    if (argc != 3 || (std::string(argv[1]) != "--goose" && std::string(argv[1]) != "--bench-listen")) {
        std::cerr << "Usage: mg-observer --goose IFACE | --bench-listen PORT\n";
        return 2;
    }
    std::mutex mutex;
    std::map<std::string, mg::PeerState> streams;
    std::map<std::string, long long> expires;
    const auto handler = [&](const mg::PeerState& state) {
        std::lock_guard<std::mutex> lock(mutex);
        const bool changed = !expires.count(state.publisher) || expires[state.publisher] == 0 ||
            !state.sameContent(streams[state.publisher]);
        streams[state.publisher] = state;
        expires[state.publisher] = mg::nowMs() + state.ttlMs;
        if (!changed) return;
        std::ostringstream line;
        line << "OBS " << state.publisher << " stNum=" << state.stNum;
        const auto* bay = mg::findBay(state.publisher);
        for (size_t i = 0; bay && i < state.values.size(); ++i)
            line << ' ' << bay->members[i] << '=' << state.values[i];
        line << " good=" << state.good;
        mg::say(line.str());
    };
    std::vector<std::string> publishers;
    for (const auto& bay : mg::bays())
        if (bay.appId) publishers.push_back(bay.name);
    auto subscription = std::string(argv[1]) == "--goose"
        ? mg::subscribeGoose(argv[2], publishers, handler)
        : mg::subscribeBench(std::atoi(argv[2]), publishers, handler);
    if (!subscription) {
        std::cerr << "Unable to start the subscription" << std::endl;
        return 1;
    }
    mg::say("READY observer");
    std::thread([] {
        for (std::string line; std::getline(std::cin, line);)
            if (line == "quit") break;
        std::_Exit(0);
    }).detach();
    while (true) {
        {
            std::lock_guard<std::mutex> lock(mutex);
            for (auto& entry : expires) {
                if (entry.second != 0 && mg::nowMs() >= entry.second) {
                    entry.second = 0;
                    mg::say("OBS " + entry.first + " STALE");
                }
            }
        }
        mg::sleepMs(20);
    }
}
