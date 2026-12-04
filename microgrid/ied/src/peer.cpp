#include "peer.hpp"
#include "common.hpp"
#include <algorithm>
#include <atomic>
#include "hal_socket.h"
#include "iec61850_common.h"
#ifdef MG_GOOSE
#include "goose_receiver.h"
#include "goose_subscriber.h"
#include "mms_value.h"
#endif

namespace mg {

// ------------------------------------------------------------------ GOOSE

#ifdef MG_GOOSE
namespace {

struct Stream {
    const Bay* bay = nullptr;
    std::string dataSet;
    PeerHandler* handler = nullptr;
    bool seen = false;
    uint32_t stNum = 0;
    uint32_t sqNum = 0;
    long long expiresAt = 0;
};

bool readMember(MmsValue* values, int index, char kind, int& out)
{
    auto value = MmsValue_getElement(values, index);
    if (!value) return false;
    if (kind == 'B') {
        if (MmsValue_getType(value) != MMS_BOOLEAN) return false;
        out = MmsValue_getBoolean(value) ? 1 : 0;
        return true;
    }
    if (MmsValue_getType(value) != MMS_BIT_STRING || MmsValue_getBitStringSize(value) != 2) return false;
    out = static_cast<int>(Dbpos_fromMmsValue(value));
    return true;
}

bool readQuality(MmsValue* values, int index, bool& good)
{
    auto value = MmsValue_getElement(values, index);
    if (!value || MmsValue_getType(value) != MMS_BIT_STRING || MmsValue_getBitStringSize(value) != 13) return false;
    good = good && Quality_fromMmsValue(value) == QUALITY_VALIDITY_GOOD;
    return true;
}

void onGoose(::GooseSubscriber subscriber, void* context)
{
    auto& stream = *static_cast<Stream*>(context);
    if (!GooseSubscriber_isValid(subscriber) || GooseSubscriber_isTest(subscriber) ||
        GooseSubscriber_needsCommission(subscriber) || GooseSubscriber_getConfRev(subscriber) != 1 ||
        stream.dataSet != GooseSubscriber_getDataSet(subscriber)) return;
    const auto& layout = stream.bay->layout;
    auto values = GooseSubscriber_getDataSetValues(subscriber);
    if (!values || MmsValue_getArraySize(values) != 2 * layout.size()) return;

    PeerState state;
    state.publisher = stream.bay->name;
    state.stNum = GooseSubscriber_getStNum(subscriber);
    state.sqNum = GooseSubscriber_getSqNum(subscriber);
    state.ttlMs = GooseSubscriber_getTimeAllowedToLive(subscriber);
    state.good = true;
    if (state.ttlMs == 0) return;
    for (size_t i = 0; i < layout.size(); ++i) {
        int value = 0;
        const int index = static_cast<int>(2 * i);
        if (!readMember(values, index, layout[i], value) || !readQuality(values, index + 1, state.good)) return;
        state.values.push_back(value);
    }

    // Reject replays and duplicates while the stream is alive. After expiry a
    // restarted publisher may begin again from a lower stNum.
    const auto now = nowMs();
    if (stream.seen && now < stream.expiresAt) {
        const uint32_t difference = state.stNum == stream.stNum
            ? state.sqNum - stream.sqNum : state.stNum - stream.stNum;
        if (difference == 0 || difference >= 0x80000000U) return;
    }
    stream.seen = true;
    stream.stNum = state.stNum;
    stream.sqNum = state.sqNum;
    stream.expiresAt = now + state.ttlMs;
    (*stream.handler)(state);
}

class GooseSet : public Subscriber {
public:
    GooseSet(const std::string& interfaceName, const std::vector<std::string>& publishers, PeerHandler handler)
        : handler_(std::move(handler)), receiver_(GooseReceiver_create())
    {
        GooseReceiver_setInterfaceId(receiver_, interfaceName.c_str());
        for (const auto& name : publishers) {
            const Bay* bay = findBay(name);
            if (!bay) continue;
            auto stream = std::make_unique<Stream>();
            stream->bay = bay;
            stream->dataSet = name + "LD0/LLN0$Peer";
            stream->handler = &handler_;
            std::string control = name + "LD0/LLN0$GO$gcbPeer";
            uint8_t mac[6] = {0x01, 0x0c, 0xcd, 0x01, 0x00, bay->mac};
            auto subscriber = ::GooseSubscriber_create(&control[0], nullptr);
            GooseSubscriber_setDstMac(subscriber, mac);
            GooseSubscriber_setAppId(subscriber, bay->appId);
            GooseSubscriber_setListener(subscriber, onGoose, stream.get());
            GooseReceiver_addSubscriber(receiver_, subscriber);
            streams_.push_back(std::move(stream));
        }
        GooseReceiver_start(receiver_);
    }

    ~GooseSet() override
    {
        if (GooseReceiver_isRunning(receiver_)) GooseReceiver_stop(receiver_);
        GooseReceiver_destroy(receiver_);
    }

    bool running() { return GooseReceiver_isRunning(receiver_); }

private:
    PeerHandler handler_;
    ::GooseReceiver receiver_;
    std::vector<std::unique_ptr<Stream>> streams_;
};

}

std::unique_ptr<Subscriber> subscribeGoose(const std::string& interfaceName,
    const std::vector<std::string>& publishers, PeerHandler handler)
{
    auto set = std::make_unique<GooseSet>(interfaceName, publishers, std::move(handler));
    if (!set->running()) return nullptr;
    return set;
}
#else
std::unique_ptr<Subscriber> subscribeGoose(const std::string&, const std::vector<std::string>&, PeerHandler)
{
    return nullptr;
}
#endif

// ------------------------------------------------------------------ bench

namespace {

class BenchSet : public Subscriber {
public:
    BenchSet(UdpSocket socket, std::vector<std::string> publishers, PeerHandler handler)
        : socket_(socket), publishers_(std::move(publishers)), handler_(std::move(handler))
    {
        worker_ = std::thread([this] { run(); });
    }

    ~BenchSet() override
    {
        running_ = false;
        worker_.join();
        Socket_destroy(reinterpret_cast<Socket>(socket_));
    }

private:
    void run()
    {
        std::map<std::string, std::pair<std::pair<uint32_t, uint32_t>, long long>> seen;
        while (running_) {
            char from[100];
            uint8_t buffer[256];
            const int count = UdpSocket_receiveFrom(socket_, from, sizeof(from), buffer, sizeof(buffer) - 1);
            if (count <= 0) {
                sleepMs(5);
                continue;
            }
            const auto parts = words(std::string(reinterpret_cast<char*>(buffer), count));
            if (parts.size() < 6 || parts[0] != "BENCH") continue;
            if (std::find(publishers_.begin(), publishers_.end(), parts[1]) == publishers_.end()) continue;
            const Bay* bay = findBay(parts[1]);
            if (!bay || parts.size() != 6 + bay->layout.size()) continue;
            const auto number = [&](size_t i) { return std::strtol(parts[i].c_str(), nullptr, 10); };
            PeerState state;
            state.publisher = parts[1];
            state.stNum = static_cast<uint32_t>(number(2));
            state.sqNum = static_cast<uint32_t>(number(3));
            state.ttlMs = static_cast<uint32_t>(number(4));
            state.good = number(5) != 0;
            for (size_t i = 6; i < parts.size(); ++i) state.values.push_back(static_cast<int>(number(i)));
            const auto now = nowMs();
            const auto previous = seen.find(state.publisher);
            if (previous != seen.end() && now < previous->second.second) {
                const auto last = previous->second.first;
                if (state.stNum < last.first || (state.stNum == last.first && state.sqNum <= last.second)) continue;
            }
            seen[state.publisher] = {{state.stNum, state.sqNum}, now + state.ttlMs};
            handler_(state);
        }
    }

    UdpSocket socket_;
    std::vector<std::string> publishers_;
    PeerHandler handler_;
    std::atomic<bool> running_{true};
    std::thread worker_;
};

}

std::unique_ptr<Subscriber> subscribeBench(int port, const std::vector<std::string>& publishers, PeerHandler handler)
{
    auto socket = UdpSocket_create();
    if (!socket) return nullptr;
    if (!UdpSocket_bind(socket, "127.0.0.1", port)) {
        Socket_destroy(reinterpret_cast<Socket>(socket));
        return nullptr;
    }
    return std::make_unique<BenchSet>(socket, publishers, std::move(handler));
}

struct BenchPublisher::Impl {
    std::string name;
    std::vector<std::string> destinations;
    UdpSocket socket = UdpSocket_create();
    PeerState last;
    bool sent = false;
    long long sentAt = 0;
};

BenchPublisher::BenchPublisher(std::string name, std::vector<std::string> destinations) : impl_(new Impl)
{
    impl_->name = std::move(name);
    impl_->destinations = std::move(destinations);
}

BenchPublisher::~BenchPublisher()
{
    if (impl_->socket) Socket_destroy(reinterpret_cast<Socket>(impl_->socket));
}

void BenchPublisher::publish(PeerState state)
{
    auto& self = *impl_;
    const auto now = nowMs();
    const bool changed = !self.sent || !state.sameContent(self.last);
    if (!changed && now - self.sentAt < 200) return;
    state.stNum = self.sent ? self.last.stNum + (changed ? 1 : 0) : 1;
    state.sqNum = changed ? 0 : self.last.sqNum + 1;
    self.last = state;
    self.sent = true;
    self.sentAt = now;
    std::ostringstream message;
    message << "BENCH " << self.name << ' ' << state.stNum << ' ' << state.sqNum << " 1000 " << state.good;
    for (const int value : state.values) message << ' ' << value;
    auto text = message.str();
    for (const auto& destination : self.destinations) {
        std::string host;
        int port = 0;
        if (splitAddress(destination, host, port))
            UdpSocket_sendTo(self.socket, host.c_str(), port, reinterpret_cast<uint8_t*>(&text[0]),
                static_cast<int>(text.size()));
    }
}

}
