// Virtual bay IED. One program for every bay in bays.hpp.
// MMS server with select-before-operate and buffered reports, GOOSE publication
// and subscription, and local close permissives. Position comes only from the
// plant's field I/O feedback.
#include "common.hpp"
#include "peer.hpp"
#include <atomic>
#include <csignal>
#include <deque>
#include <iostream>
#include "hal_socket.h"
#include "hal_time.h"
#include "iec61850_server.h"
#include "iec61850_config_file_parser.h"   // needs the server header first

namespace {

using mg::nowMs;
using mg::Bay;

constexpr int maxSwitches = 3;

constexpr int fieldStaleMs = 500;
constexpr int guardMs = 150;         // incomer close: time for the peer to see our intent
constexpr int feedbackMs = 3000;     // field feedback deadline for one operation
constexpr int abandonedMs = 5000;

volatile std::sig_atomic_t running = 1;
void stop(int) { running = 0; }

struct Inputs {
    long long at = 0;
    int position[maxSwitches] = {3, 3, 3};
    bool ready[maxSwitches] = {false, false, false};   // equipment behind a switch is healthy
    bool path = false;
    bool loadLive = true;
    bool loadLockout = true;
    bool zoneLockout = true;         // transformer or microgrid bus, by bay
    std::map<std::string, std::string> extra;          // other measured flags
    bool flag(const char* name) const
    {
        const auto found = extra.find(name);
        return found != extra.end() && found->second == "1";
    }
    bool fresh() const { return at != 0 && nowMs() - at < fieldStaleMs; }
};

struct Subscribed {
    mg::PeerState state;
    long long expires = 0;
};

struct Operation {
    bool active = false;
    bool issued = false;
    bool close = false;
    bool rejected = false;
    long long since = 0;
};

class Ied {
public:
    explicit Ied(const Bay& bay)
        : bay_(bay), count_(static_cast<int>(bay.tags.size()))
    {
    }

    bool start(const std::string& modelFile, const std::string& bind, int mmsPort, const std::string& gooseInterface)
    {
        model_ = ConfigFileParser_createModelFromConfigFileEx(modelFile.c_str());
        if (!model_) {
            std::cerr << "Cannot load model " << modelFile << std::endl;
            return false;
        }
        auto config = IedServerConfig_create();
        IedServerConfig_setEdition(config, IEC_61850_EDITION_2);
        server_ = IedServer_createWithConfig(model_, nullptr, config);
        IedServerConfig_destroy(config);
        std::map<std::string, int> instances;
        for (int i = 0; i < count_; ++i) {
            const std::string n = std::to_string(i + 1);
            const std::string cls = bay_.tags[i] == "NE1" ? "XSWI" : "XCBR";
            position_[i] = object("LD0/" + cls + std::to_string(++instances[cls]) + ".Pos");
            control_[i] = object("LD0/CSWI" + n + ".Pos");
            enable_[i] = object("LD0/CILO" + n + ".EnaCls");
            if (!position_[i] || !control_[i] || !enable_[i]) return false;
            handle_[i] = {this, i};
            IedServer_setPerformCheckHandler(server_, control_[i], check, &handle_[i]);
            IedServer_setControlHandler(server_, control_[i], operate, &handle_[i]);
        }
        for (int i = 0; i < 7; ++i) signal_[i] = object("LD0/GGIO1.Ind" + std::to_string(i + 1));
        for (size_t i = 0; i < bay_.subscriptions.size(); ++i) {
            supervision_.push_back(object("LD0/LGOS" + std::to_string(i + 1) + ".St"));
            if (!supervision_.back()) return false;
        }
        publishModel();
        IedServer_setLocalIpAddress(server_, bind.c_str());
        IedServer_start(server_, mmsPort);
        if (!IedServer_isRunning(server_)) {
            std::cerr << "MMS server failed to start on port " << mmsPort << std::endl;
            return false;
        }
        if (!gooseInterface.empty()) {
#ifdef MG_GOOSE
            IedServer_setGooseInterfaceId(server_, gooseInterface.c_str());
            IedServer_enableGoosePublishing(server_);
            goose_ = true;
#endif
        }
        return true;
    }

    ~Ied()
    {
        if (server_) {
            IedServer_stop(server_);
            IedServer_destroy(server_);
        }
        if (model_) IedModel_destroy(model_);
    }

    void peer(const mg::PeerState& state)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        if (dropPeer_) return;
        const auto known = peers_.find(state.publisher);
        if (known == peers_.end() || known->second.state.value(0) != state.value(0))
            mg::say("SEEN " + state.publisher + " position=" + std::to_string(state.value(0)));
        peers_[state.publisher] = {state, nowMs() + state.ttlMs};
    }

    void field(const std::vector<std::string>& parts)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        if (parts.size() >= 2 && parts[0] == "REJECT") {
            for (int i = 0; i < count_; ++i)
                if (parts[1] == bay_.tags[i] && operation_[i].active) operation_[i].rejected = true;
            return;
        }
        if (parts.empty() || parts[0] != "IN") return;
        std::map<std::string, std::string> values;
        for (size_t i = 1; i < parts.size(); ++i) {
            const auto equals = parts[i].find('=');
            if (equals != std::string::npos) values[parts[i].substr(0, equals)] = parts[i].substr(equals + 1);
        }
        for (const auto key : {"path", "loadlive", "lockout_load", "lockout_zone"})
            if (!values.count(key)) return;
        for (const auto& tag : bay_.tags)
            if (!values.count(tag)) return;
        for (int i = 0; i < count_; ++i) {
            const auto& text = values[bay_.tags[i]];
            inputs_.position[i] = text == "closed" ? DBPOS_ON : text == "open" ? DBPOS_OFF
                : text == "intermediate" ? DBPOS_INTERMEDIATE_STATE : DBPOS_BAD_STATE;
            const auto ready = values.find("ready" + std::to_string(i + 1));
            inputs_.ready[i] = ready == values.end() || ready->second == "1";
        }
        inputs_.extra = values;
        inputs_.path = values["path"] == "1";
        inputs_.loadLive = values["loadlive"] == "1";
        inputs_.loadLockout = values["lockout_load"] == "1";
        inputs_.zoneLockout = values["lockout_zone"] == "1";
        inputs_.at = nowMs();
    }

    void fieldLost()
    {
        std::lock_guard<std::mutex> lock(mutex_);
        inputs_.at = 0;
        outbox_.clear();
    }

    std::vector<std::string> takeOutbox()
    {
        std::lock_guard<std::mutex> lock(mutex_);
        std::vector<std::string> result(outbox_.begin(), outbox_.end());
        outbox_.clear();
        return result;
    }

    void testHook(const std::vector<std::string>& parts)
    {
        if (parts.size() != 2) return;
        if (parts[0] == "clock-skew") {
            clockSkewMs_ = std::strtoll(parts[1].c_str(), nullptr, 10);
            forceRepublish_ = true;     // the skew alone doesn't change any value, so nothing
                                        // would otherwise republish the "t" that carries it
            mg::say("HOOK clock-skew " + parts[1]);
            return;
        }
        const bool on = parts[1] == "on";
        std::lock_guard<std::mutex> lock(mutex_);
        if (parts[0] == "drop-peer") {
            dropPeer_ = on;
            if (on)
                for (auto& entry : peers_)
                    entry.second.expires = std::min(entry.second.expires, nowMs() + entry.second.state.ttlMs);
        } else if (parts[0] == "mute") {
            mute_ = on;
#ifdef MG_GOOSE
            if (goose_) {
                if (on) IedServer_disableGoosePublishing(server_);
                else IedServer_enableGoosePublishing(server_);
            }
#endif
        } else return;
        mg::say("HOOK " + parts[0] + ' ' + parts[1]);
    }

    // Called from the main loop only.
    void cycle(mg::BenchPublisher* bench)
    {
        publishModel();
        mg::PeerState state;
        bool muted;
        {
            std::lock_guard<std::mutex> lock(mutex_);
            for (auto& op : operation_)
                if (op.active && nowMs() - op.since > abandonedMs) op = Operation{};
            if (is("BUSPROT")) busProtection();
            else zoneProtection();
            automaticTrips();
            for (const auto& name : bay_.subscriptions) {
                const bool valid = peerValid(name);
                if (valid != wasValid_[name]) {
                    wasValid_[name] = valid;
                    mg::say("PEER " + name + (valid ? " VALID" : " UNAVAILABLE"));
                }
            }
            state.values = publication();
            state.good = inputs_.fresh();
            muted = mute_;
        }
        if (bench && !muted && bay_.appId) bench->publish(state);
    }

private:
    struct Handle {
        Ied* ied;
        int index;
    };

    DataObject* object(const std::string& reference)
    {
        auto node = IedModel_getModelNodeByShortObjectReference(model_, reference.c_str());
        if (!node) std::cerr << "Model is missing " << reference << std::endl;
        return reinterpret_cast<DataObject*>(node);
    }

    static DataAttribute* attribute(DataObject* point, const char* name)
    {
        return reinterpret_cast<DataAttribute*>(ModelNode_getChild(reinterpret_cast<ModelNode*>(point), name));
    }

    bool is(const char* name) const { return std::string(bay_.name) == name; }

    // A deliberately wrong clock, injected via --test-hooks for the log-correlation
    // exercise. Shows up only in this IED's reported point timestamps (MMS and, via
    // the gateway, IEC 104); GOOSE's own timing is unaffected.
    uint64_t skewedTimeMs() const
    {
        return static_cast<uint64_t>(static_cast<int64_t>(Hal_getTimeInMs()) + clockSkewMs_.load());
    }

    bool peerValid(const std::string& name) const
    {
        const auto found = peers_.find(name);
        return found != peers_.end() && found->second.state.good && nowMs() < found->second.expires;
    }

    const mg::PeerState& peerState(const std::string& name) const { return peers_.at(name).state; }

    bool incomer() const { return is("TRANSFORMER") || is("MICRO_IN"); }

    // Switches that connect a source or a load-bus incomer. Their close is announced
    // over GOOSE and re-checked after a guard time.
    bool guarded(int index) const
    {
        if (incomer() || is("BESS") || is("GENSET")) return index == 0;
        return is("DER") && index > 0;
    }

    bool pending() const
    {
        for (int i = 0; i < count_; ++i)
            if (guarded(i) && operation_[i].active && operation_[i].close) return true;
        return false;
    }

    static bool inZone(const std::string& tag, int zone)
    {
        if (zone == 0) return tag == "Q3" || tag == "Q2-1" || tag.rfind("Q3-", 0) == 0;       // load bus
        return tag == "Q2-1" || tag == "Q2" || tag == "Q2A" || tag == "Q2B" || tag == "Q2C" ||
            tag == "Q2D" || tag == "Q2E";                                                      // microgrid bus
    }

    bool zonedSubscriber() const
    {
        return std::find(bay_.subscriptions.begin(), bay_.subscriptions.end(), "BUSPROT") != bay_.subscriptions.end();
    }

    // True once per operator reset of the zone. The first value seen is only recorded.
    bool resetRequested(int zone)
    {
        const auto found = inputs_.extra.find(zone == 0 ? "reset_load" : "reset_micro");
        if (!inputs_.fresh() || found == inputs_.extra.end()) return false;
        const bool changed = !resetSeen_[zone].empty() && resetSeen_[zone] != found->second;
        resetSeen_[zone] = found->second;
        return changed;
    }

    // BUSPROT: latch a bus fault, publish it, and hold it until a hand reset.
    void busProtection()
    {
        static const char* const names[] = {"load_bus", "micro_bus"};
        for (int zone = 0; zone < 2; ++zone) {
            const bool fault = inputs_.fresh() && inputs_.flag(zone == 0 ? "fault_load" : "fault_micro");
            if (resetRequested(zone) && !fault) latched_[zone] = false;
            if (fault && !latched_[zone]) {
                latched_[zone] = true;
                zoneSent_[zone] = 0;
                mg::say(std::string("ZONE ") + names[zone] + " fault: trip published");
            }
            const bool acknowledged = zone == 0 ? inputs_.loadLockout : inputs_.zoneLockout;
            if (latched_[zone] && !acknowledged && nowMs() - zoneSent_[zone] > 1000) {
                zoneSent_[zone] = nowMs();
                outbox_.push_back(std::string("ZONE ") + names[zone]);
            }
        }
    }

    // Subscribers latch their own lockout from GCB_ZONE and trip their breakers. The
    // latch survives loss of further messages and needs a hand reset.
    void zoneProtection()
    {
        if (!zonedSubscriber()) return;
        for (int zone = 0; zone < 2; ++zone) {
            if (resetRequested(zone)) releaseUntil_[zone] = nowMs() + 2000;
            const bool valid = peerValid("BUSPROT");
            const bool trip = valid && peerState("BUSPROT").value(zone) == 1;
            if (trip && !latched_[zone]) {
                latched_[zone] = true;
                mg::say(std::string("ZONE lockout latched: ") + (zone == 0 ? "load bus" : "microgrid bus"));
            } else if (latched_[zone] && valid && !trip && nowMs() < releaseUntil_[zone]) {
                latched_[zone] = false;
                releaseUntil_[zone] = 0;
                mg::say(std::string("ZONE lockout reset: ") + (zone == 0 ? "load bus" : "microgrid bus"));
            }
        }
        for (int i = 0; i < count_; ++i) {
            const bool tripped = (latched_[0] && inZone(bay_.tags[i], 0)) || (latched_[1] && inZone(bay_.tags[i], 1));
            const bool closing = operation_[i].active && operation_[i].close && operation_[i].issued;
            if (!tripped || !inputs_.fresh() || (inputs_.position[i] == DBPOS_OFF && !closing) ||
                nowMs() - tripSent_[i] < 1000) continue;
            tripSent_[i] = nowMs();
            outbox_.push_back("TRIP " + bay_.tags[i]);
            mg::say("TRIP " + bay_.tags[i] + ": bus zone lockout");
        }
    }

    // DER opens a generator breaker when MOTOR reports that its drive is lost.
    void automaticTrips()
    {
        if (!is("DER") || !inputs_.fresh() || !peerValid("MOTOR")) return;
        for (int i = 1; i <= 2; ++i) {            // Q2B follows drive 2, Q2C drive 1
            const bool lost = peerState("MOTOR").value(i == 1 ? 3 : 2) == 0;
            if (!lost || inputs_.position[i] != DBPOS_ON || nowMs() - autoSent_[i] < 1000) continue;
            autoSent_[i] = nowMs();
            outbox_.push_back("OPERATE " + bay_.tags[i] + " 0");
            mg::say("AUTO " + bay_.tags[i] + " open: motor drive lost (GOOSE from MOTOR)");
        }
    }

    // Close permissive for BESS, DG1 and the utility-driven sets onto the microgrid bus.
    std::string sourcePermissive(int index) const
    {
        if (inputs_.zoneLockout) return "microgrid-bus lockout";
        if (!inputs_.ready[index])
            return is("BESS") ? "battery unavailable" : is("GENSET") ? "DG1 is not running" : "generator is not running";
        if (is("DER")) {
            if (!peerValid("MOTOR")) return "motor status unavailable";
            if (peerState("MOTOR").value(index == 1 ? 3 : 2) != 1) return "motor drive unavailable";
        }
        // The other source bays must be visible before any source closes.
        for (const char* other : {"BESS", "DER", "GENSET"}) {
            if (is(other)) continue;
            if (!peerValid(other)) return std::string(other) + " status unavailable";
        }
        if (!inputs_.path) {                       // dead bus
            if (!peerValid("MICRO_IN")) return "earth status unavailable";
            if (peerState("MICRO_IN").value(4) != DBPOS_ON) return "NE1 is not closed";
            if (is("BESS") && !inputs_.flag("blackstart")) return "state of charge below black-start minimum";
            if (!is("BESS") && (peerState("BESS").value(0) != DBPOS_OFF || peerState("BESS").value(4) != 0))
                return "Q2D is not confirmed open and idle";
            if (!is("GENSET") && (peerState("GENSET").value(0) != DBPOS_OFF || peerState("GENSET").value(4) != 0))
                return "Q2E is not confirmed open and idle";
            if (!is("DER") && (peerState("DER").value(1) != DBPOS_OFF || peerState("DER").value(2) != DBPOS_OFF ||
                               peerState("DER").value(4) != 0))
                return "generator breakers are not confirmed open and idle";
            return "";
        }
        if (is("GENSET") && peerState("DER").value(3) != 0) return "parallel operation with the motor-generator sets is excluded";
        if (is("DER") && peerState("GENSET").value(2) != 0) return "parallel operation with DG1 is excluded";
        if (!inputs_.flag("sync")) return "synchronism check not satisfied";
        return "";
    }

    // The values of this bay's GOOSE dataset, in layout order. Called with the lock held.
    std::vector<int> publication() const
    {
        const bool fresh = inputs_.fresh();
        const auto position = [&](int i) { return fresh ? inputs_.position[i] : static_cast<int>(DBPOS_BAD_STATE); };
        const int path = fresh && inputs_.path;
        const int lockout = inputs_.loadLockout || inputs_.zoneLockout;
        const auto flag = [&](const char* name) { return static_cast<int>(fresh && inputs_.flag(name)); };
        const int intent = pending() ? 1 : 0;
        if (!bay_.appId) return {};
        if (is("BUSPROT")) return {latched_[0] ? 1 : 0, latched_[1] ? 1 : 0};
        if (is("MOTOR")) return {position(0), position(1), fresh && inputs_.ready[1], fresh && inputs_.ready[0]};
        if (is("BESS")) return {position(0), flag("forming"), flag("reserve"), fresh && inputs_.ready[0], intent};
        if (is("DER")) return {position(0), position(1), position(2), flag("mg"), intent};
        if (is("GENSET")) return {position(0), fresh && inputs_.ready[0], flag("forming"), flag("fuel"), intent};
        std::vector<int> values = {position(0), path, lockout, pending() ? 1 : 0};
        if (is("MICRO_IN")) values.push_back(position(1));
        return values;
    }

    // Close or open permissive. Empty string means permitted.
    std::string permissive(int index, bool close) const
    {
        if (!inputs_.fresh()) return "field data unavailable";
        if (!close) {
            if (is("MICRO_IN") && index == 1 && inputs_.path) return "microgrid bus is energized";
            return "";
        }
        // Switches inside a bus zone depend on live, healthy bus protection data.
        if (zonedSubscriber())
            for (int zone = 0; zone < 2; ++zone) {
                if (!inZone(bay_.tags[index], zone)) continue;
                if (latched_[zone]) return "bus zone lockout";
                if (!peerValid("BUSPROT")) return "bus protection status unavailable";
            }
        if (is("UTILITY")) return inputs_.zoneLockout ? "utility lockout" : "";
        if (is("MOTOR")) {
            if (!inputs_.ready[index]) return "motor trip not cleared";
            if (!peerValid("UTILITY")) return "utility status unavailable";
            const auto& utility = peerState("UTILITY");
            if (utility.value(0) != DBPOS_ON || utility.value(1) != 1) return "utility supply unavailable";
            return "";
        }
        if (is("BESS") || is("GENSET")) return sourcePermissive(index);
        // Load bays: local lockouts here; capacity and pickup permission stay with the supervisor.
        if (is("FLEX")) {
            if (index == 0) return inputs_.zoneLockout ? "microgrid-bus lockout" : "";
            return inputs_.loadLockout ? "load-bus lockout" : "";
        }
        if (is("ESSENTIAL")) {
            if (inputs_.loadLockout) return "load-bus lockout";
            if (index == 0 && peerValid("BESS") && peerState("BESS").value(1) == 1 && peerState("BESS").value(2) == 1)
                return "battery reserve: essential services only";
            return "";
        }
        if (is("FACILITIES")) {
            if (index == 0) return "G3 parallel operation is excluded from the training model";
            return inputs_.loadLockout ? "load-bus lockout" : "";
        }
        if (is("DER")) {
            if (index > 0) return sourcePermissive(index);
            if (inputs_.zoneLockout) return "microgrid-bus lockout";
            return inputs_.ready[0] ? "" : "PV unavailable";
        }
        if (index == 1) {
            if (is("TRANSFORMER") && inputs_.zoneLockout) return "transformer lockout";
            return "";
        }
        // Load-bus incomers: Q3 and Q2-1 exclude each other over GOOSE.
        const bool micro = is("MICRO_IN");
        if (inputs_.loadLockout) return "load-bus lockout";
        if (inputs_.zoneLockout) return micro ? "microgrid-bus lockout" : "transformer lockout";
        const std::string other = micro ? "TRANSFORMER" : "MICRO_IN";
        if (!peerValid(other)) return "peer status unavailable";
        if (peerState(other).value(0) != DBPOS_OFF) return "peer incomer is not confirmed open";
        if (peerState(other).value(3) != 0) return "peer incomer close in progress";
        if (!inputs_.path) return micro ? "microgrid bus is not energized" : "transformer path unavailable";
        if (inputs_.loadLive) return "load bus is not dead";
        if (micro && inputs_.position[1] != DBPOS_ON) return "NE1 is not closed";
        return "";
    }

    static CheckHandlerResult check(ControlAction action, void* context, MmsValue* value, bool test, bool)
    {
        auto& handle = *static_cast<Handle*>(context);
        auto& self = *handle.ied;
        if (test || !value || MmsValue_getType(value) != MMS_BOOLEAN) return CONTROL_VALUE_INVALID;
        std::lock_guard<std::mutex> lock(self.mutex_);
        if (self.operation_[handle.index].active) {
            ControlAction_setAddCause(action, ADD_CAUSE_COMMAND_ALREADY_IN_EXECUTION);
            return CONTROL_OBJECT_ACCESS_DENIED;
        }
        const bool close = MmsValue_getBoolean(value);
        const auto reason = self.permissive(handle.index, close);
        if (reason.empty()) return CONTROL_ACCEPTED;
        mg::say("BLOCKED " + self.bay_.tags[handle.index] + (close ? " close: " : " open: ") + reason);
        ControlAction_setAddCause(action, ADD_CAUSE_BLOCKED_BY_INTERLOCKING);
        return CONTROL_OBJECT_ACCESS_DENIED;
    }

    // Called repeatedly while it returns WAITING. Command acceptance, field
    // dispatch and confirmed position are separate stages.
    static ControlHandlerResult operate(ControlAction action, void* context, MmsValue* value, bool test)
    {
        auto& handle = *static_cast<Handle*>(context);
        auto& self = *handle.ied;
        const int i = handle.index;
        if (test || !value || MmsValue_getType(value) != MMS_BOOLEAN) return CONTROL_RESULT_FAILED;
        const bool close = MmsValue_getBoolean(value);
        std::lock_guard<std::mutex> lock(self.mutex_);
        auto& op = self.operation_[i];
        const auto fail = [&](const std::string& reason, ControlAddCause cause) {
            mg::say("FAILED " + self.bay_.tags[i] + (close ? " close: " : " open: ") + reason);
            ControlAction_setError(action, CONTROL_ERROR_UNKNOWN);   // a negative termination
            ControlAction_setAddCause(action, cause);
            op = Operation{};
            return CONTROL_RESULT_FAILED;
        };
        if (!op.active) {
            const auto reason = self.permissive(i, close);
            if (!reason.empty()) return fail(reason, ADD_CAUSE_BLOCKED_BY_INTERLOCKING);
            op = Operation{true, false, close, false, nowMs()};
            return CONTROL_RESULT_WAITING;
        }
        if (op.close != close) return CONTROL_RESULT_FAILED;
        if (!op.issued) {
            if (close && self.guarded(i) && nowMs() - op.since < guardMs) return CONTROL_RESULT_WAITING;
            // Evaluated again after the guard: a peer that is also closing wins nothing.
            const auto reason = self.permissive(i, close);
            if (!reason.empty()) return fail(reason, ADD_CAUSE_BLOCKED_BY_INTERLOCKING);
            self.outbox_.push_back("OPERATE " + self.bay_.tags[i] + (close ? " 1" : " 0"));
            op.issued = true;
            op.since = nowMs();
            mg::say("ISSUED " + self.bay_.tags[i] + (close ? " close" : " open"));
            return CONTROL_RESULT_WAITING;
        }
        if (self.inputs_.fresh() && self.inputs_.position[i] == (close ? DBPOS_ON : DBPOS_OFF)) {
            mg::say("CONFIRMED " + self.bay_.tags[i] + (close ? " closed" : " open"));
            op = Operation{};
            return CONTROL_RESULT_OK;
        }
        if (op.rejected) return fail("plant refused the operation", ADD_CAUSE_BLOCKED_BY_PROCESS);
        if (nowMs() - op.since > feedbackMs) return fail("no position feedback", ADD_CAUSE_TIME_LIMIT_OVER);
        return CONTROL_RESULT_WAITING;
    }

    void setBool(DataObject* point, bool value, bool good)
    {
        const auto now = skewedTimeMs();
        auto status = attribute(point, "stVal");
        auto quality = attribute(point, "q");
        const Quality flags = good ? QUALITY_VALIDITY_GOOD : QUALITY_VALIDITY_INVALID;
        auto& last = last_[point];
        const int packed = (value ? 1 : 0) | (good ? 2 : 0);
        if (last.first && last.second == packed) return;
        last = {true, packed};
        IedServer_updateUTCTimeAttributeValue(server_, attribute(point, "t"), now);
        IedServer_updateQuality(server_, quality, flags);
        IedServer_updateBooleanAttributeValue(server_, status, value);
    }

    void setPosition(DataObject* point, int value, bool good)
    {
        auto& last = last_[point];
        const int packed = value * 2 + (good ? 1 : 0);
        if (last.first && last.second == packed) return;
        last = {true, packed};
        IedServer_updateUTCTimeAttributeValue(server_, attribute(point, "t"), skewedTimeMs());
        IedServer_updateQuality(server_, attribute(point, "q"), good ? QUALITY_VALIDITY_GOOD : QUALITY_VALIDITY_INVALID);
        IedServer_updateDbposValue(server_, attribute(point, "stVal"), static_cast<Dbpos>(value));
    }

    void publishModel()
    {
        Inputs inputs;
        bool enabled[maxSwitches] = {}, intent, latched[2];
        std::vector<bool> valid;
        {
            std::lock_guard<std::mutex> lock(mutex_);
            inputs = inputs_;
            for (int i = 0; i < count_; ++i) enabled[i] = permissive(i, true).empty();
            for (const auto& name : bay_.subscriptions) valid.push_back(peerValid(name));
            intent = pending();
            latched[0] = latched_[0];
            latched[1] = latched_[1];
        }
        const bool fresh = inputs.fresh();
        if (forceRepublish_.exchange(false)) last_.clear();   // safe: publishModel runs on one thread
        IedServer_lockDataModel(server_);
        for (int i = 0; i < count_; ++i) {
            const int position = fresh ? inputs.position[i] : DBPOS_BAD_STATE;
            const bool good = fresh && position != DBPOS_BAD_STATE;
            setPosition(position_[i], position, good);
            setPosition(control_[i], position, good);
            setBool(enable_[i], enabled[i], true);
        }
        setBool(signal_[0], fresh && inputs.path, fresh);
        setBool(signal_[1], inputs.loadLockout || inputs.zoneLockout || latched[0] || latched[1], fresh);
        setBool(signal_[2], inputs.loadLive, fresh);
        setBool(signal_[3], intent, true);
        // Ind5 onwards carry the bay-specific signals of its GOOSE dataset.
        std::vector<bool> extras;
        if (is("MOTOR")) extras = {inputs.ready[1], inputs.ready[0]};
        if (is("BESS")) extras = {inputs.flag("forming"), inputs.flag("reserve"), inputs.ready[0]};
        if (is("DER")) extras = {inputs.flag("mg")};
        if (is("GENSET")) extras = {inputs.ready[0], inputs.flag("forming"), inputs.flag("fuel")};
        if (is("ESSENTIAL")) extras = {inputs.flag("ups_battery"), inputs.flag("ups_low")};
        if (is("BUSPROT")) extras = {latched[0], latched[1]};
        for (size_t i = 0; i < extras.size(); ++i) setBool(signal_[4 + i], fresh && extras[i], fresh);
        for (size_t i = 0; i < supervision_.size(); ++i) setBool(supervision_[i], valid[i], true);
        IedServer_unlockDataModel(server_);
    }

    const Bay bay_;
    const int count_;
    long long autoSent_[maxSwitches] = {};
    long long tripSent_[maxSwitches] = {};
    long long zoneSent_[2] = {};
    long long releaseUntil_[2] = {};
    bool latched_[2] = {};                 // load bus, microgrid bus
    std::string resetSeen_[2];
    IedModel* model_ = nullptr;
    IedServer server_ = nullptr;
    DataObject* position_[maxSwitches]{};
    DataObject* control_[maxSwitches]{};
    DataObject* enable_[maxSwitches]{};
    DataObject* signal_[7]{};
    std::vector<DataObject*> supervision_;
    Handle handle_[maxSwitches]{};
    std::map<DataObject*, std::pair<bool, int>> last_;

    std::mutex mutex_;
    Inputs inputs_;
    std::map<std::string, Subscribed> peers_;
    std::map<std::string, bool> wasValid_;
    Operation operation_[maxSwitches];
    std::deque<std::string> outbox_;
    bool dropPeer_ = false;
    bool mute_ = false;
    bool goose_ = false;
    std::atomic<long long> clockSkewMs_{0};
    std::atomic<bool> forceRepublish_{false};
};

void runField(Ied& ied, const std::string& name, const std::string& host, int port)
{
    while (running) {
        auto socket = TcpSocket_create();
        Socket_setConnectTimeout(socket, 500);
        if (!Socket_connect(socket, host.c_str(), port)) {
            Socket_destroy(socket);
            mg::sleepMs(300);
            continue;
        }
        mg::say("FIELD connected");
        const auto send = [&](std::string line) {
            line += '\n';
            return Socket_write(socket, reinterpret_cast<uint8_t*>(&line[0]), static_cast<int>(line.size())) ==
                static_cast<int>(line.size());
        };
        std::string pending;
        bool alive = send("HELLO " + name);
        auto heard = nowMs();
        while (running && alive) {
            for (const auto& line : ied.takeOutbox()) alive = alive && send(line);
            uint8_t buffer[512];
            const int count = Socket_read(socket, buffer, sizeof(buffer));
            if (count < 0) break;
            if (count == 0) {
                if (nowMs() - heard > 3000) break;
                mg::sleepMs(5);
                continue;
            }
            heard = nowMs();
            pending.append(reinterpret_cast<char*>(buffer), count);
            if (pending.size() > 8192) break;
            for (size_t end; (end = pending.find('\n')) != std::string::npos;) {
                ied.field(mg::words(pending.substr(0, end)));
                pending.erase(0, end + 1);
            }
        }
        Socket_destroy(socket);
        ied.fieldLost();
        mg::say("FIELD disconnected");
        mg::sleepMs(300);
    }
}

}

int main(int argc, char** argv)
{
    std::map<std::string, std::string> options;
    std::vector<std::string> peers;
    bool hooks = false;
    for (int i = 1; i < argc; ++i) {
        const std::string key = argv[i];
        if (key == "--test-hooks") hooks = true;
        else if (i + 1 >= argc) break;
        else if (key == "--bench-send") peers.push_back(argv[++i]);
        else options[key] = argv[++i];
    }
    const Bay* bay = mg::findBay(options["--name"]);
    std::string fieldHost;
    int fieldPort = 0;
    const int mmsPort = std::atoi(options["--mms-port"].c_str());
    const auto interfaceName = options["--goose"];
    const int benchPort = std::atoi(options["--bench-listen"].c_str());
    if (!bay || mmsPort <= 0 || !mg::splitAddress(options["--field"], fieldHost, fieldPort) ||
        interfaceName.empty() == (benchPort <= 0)) {
        std::cerr << "Usage: mg-ied --name BAY --model FILE.cfg --mms-port N --field HOST:PORT [--bind ADDR]\n"
                     "              (--goose IFACE | --bench-listen PORT --bench-send HOST:PORT ...) [--test-hooks]\n";
        return 2;
    }
#ifndef MG_GOOSE
    if (!interfaceName.empty()) {
        std::cerr << "This build has no Layer 2 GOOSE. Use Linux, or the bench peer link." << std::endl;
        return 2;
    }
#endif
    std::signal(SIGINT, stop);
    std::signal(SIGTERM, stop);

    Ied ied(*bay);
    const auto bind = options["--bind"].empty() ? std::string("127.0.0.1") : options["--bind"];
    if (!ied.start(options["--model"], bind, mmsPort, interfaceName)) return 1;
    std::unique_ptr<mg::BenchPublisher> publisher;
    const auto handler = [&ied](const mg::PeerState& state) { ied.peer(state); };
    const bool listens = !bay->subscriptions.empty();
    std::unique_ptr<mg::Subscriber> subscription;
    if (listens)
        subscription = interfaceName.empty() ? mg::subscribeBench(benchPort, bay->subscriptions, handler)
                                             : mg::subscribeGoose(interfaceName, bay->subscriptions, handler);
    if (listens && !subscription) {
        std::cerr << "Unable to start the peer subscription" << std::endl;
        return 1;
    }
    if (interfaceName.empty()) publisher.reset(new mg::BenchPublisher(bay->name, peers));
    mg::say(std::string("READY ") + bay->name + " mms=" + std::to_string(mmsPort) +
        (interfaceName.empty() ? " peer=bench(not GOOSE)" : " peer=goose:" + interfaceName));

    std::thread field(runField, std::ref(ied), std::string(bay->name), fieldHost, fieldPort);
    std::thread console([&ied, hooks] {
        for (std::string line; std::getline(std::cin, line);) {
            if (line == "quit") break;
            if (hooks) ied.testHook(mg::words(line));
        }
        running = 0;
    });
    console.detach();
    while (running) {
        ied.cycle(publisher.get());
        mg::sleepMs(20);
    }
    field.join();
    subscription.reset();
    return 0;
}
