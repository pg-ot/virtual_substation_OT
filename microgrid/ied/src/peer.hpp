#pragma once
#include "bays.hpp"
#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <vector>

namespace mg {

// One publication of a bay's "Peer" dataset. values follow the bay's layout:
// Dbpos 0 intermediate, 1 open, 2 closed, 3 bad; booleans 0 or 1.
struct PeerState {
    std::string publisher;
    uint32_t stNum = 0;
    uint32_t sqNum = 0;
    uint32_t ttlMs = 0;
    std::vector<int> values;
    bool good = false;       // every member has good quality

    int value(size_t index) const { return index < values.size() ? values[index] : -1; }
    bool sameContent(const PeerState& o) const { return values == o.values && good == o.good; }
};

using PeerHandler = std::function<void(const PeerState&)>;

class Subscriber {
public:
    virtual ~Subscriber() = default;
};

// IEC 61850-8-1 GOOSE on the named Ethernet interface (Linux builds).
// Returns null if unavailable.
std::unique_ptr<Subscriber> subscribeGoose(const std::string& interfaceName,
    const std::vector<std::string>& publishers, PeerHandler handler);

// UDP stand-in for development hosts without raw Ethernet. NOT GOOSE.
std::unique_ptr<Subscriber> subscribeBench(int port, const std::vector<std::string>& publishers, PeerHandler handler);

class BenchPublisher {
public:
    BenchPublisher(std::string name, std::vector<std::string> destinations);
    ~BenchPublisher();
    // Call frequently: sends on change and retransmits while unchanged.
    void publish(PeerState state);

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}
