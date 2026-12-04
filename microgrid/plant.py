"""Deterministic electrical process model.

The plant owns actual breaker position. A command is only a request: it can be
rejected, accepted and later confirmed by feedback, or time out. Time advances
only through step(), so scenarios are repeatable. Discrete energized states and
an active-power balance; no protection, fault-current or inverter dynamics.

Devices listed in remote_tags belong to a running bay IED: commands go to it over
MMS, it evaluates the bay interlocks and drives the mechanism through the field
interface. The rest still have their interlocks evaluated here.
"""
from . import ratings as R

OPEN, CLOSED, INTERMEDIATE = "open", "closed", "intermediate"
EPS = 1e-6


class Breaker:
    def __init__(self, tag, position):
        self.tag = tag
        self.position = position
        self.pending = None      # dict while a command is in flight
        self.failure = None      # last operation failure, cleared by the next success
        self.delay = R.OPERATE_S
        self.fail_mode = None    # None, "stuck" or "intermediate"

    @property
    def closed(self):
        return self.position == CLOSED

    @property
    def open(self):
        return self.position == OPEN


class Plant:
    def __init__(self, lineup="normal"):
        self.remote_tags = ()
        self.remote = None       # object with operate(tag, close, request) and ready(tag, close)
        self.bus_protection = False   # True while a BUSPROT IED clears bus faults
        self.reset(lineup)

    def reset(self, lineup="normal"):
        closed = R.LINEUPS[lineup]
        self.lineup = lineup
        self.time = 0.0
        self.breakers = {t: Breaker(t, CLOSED if t in closed else OPEN) for t in R.DEVICES}
        # Rises on every hand reset, including a lab reset, so IED latches release.
        previous = getattr(self, "zone_resets", {"load_bus": 0, "micro_bus": 0})
        self.zone_resets = {zone: count + 1 for zone, count in previous.items()}
        self.uncleared = {"load_bus": 0.0, "micro_bus": 0.0}
        self.available = {"utility": True, "pv": True, "bess": True, "drive1": True, "drive2": True}
        # Equipment power-limit setpoints, settable over Modbus (0.0-1.0, fraction of rating).
        self.limits = {"BESS": 1.0, "DER": 1.0, "GENSET": 1.0}
        self.lockouts = {"load_bus": False, "micro_bus": False, "transformer": False}
        self.faults = {"load_bus": False, "micro_bus": False, "transformer": False}
        self.soc = R.SOC_CEILING
        self.ups_kwh = R.UPS_KWH
        self.fuel = R.DG_FUEL_L
        self.dg_state = "stopped"
        self.dg_timer = 0.0
        self.dg_start_fails = False
        self.sync_timer = 0.0
        self.forming = None
        self.power = {"mg": 0.0, "bess": 0.0, "dg": 0.0, "pv": 0.0}
        self.over_cont = 0.0
        self.over_short = 0.0
        self.essential_lost_s = 0.0
        self.violations = []
        self.events = []
        self.sequence_number = 0
        # Request numbers keep rising across resets so a late reply cannot match.
        self.request_number = getattr(self, "request_number", 0)
        self.awaiting_result = {}   # request id -> (tag, age) for IED commands
        self._update_forming()
        self._dispatch(0.0)
        self.log("plant", f"Lineup '{lineup}' loaded", "system")

    # ---------------------------------------------------------------- events
    def log(self, origin, detail, kind="info", request=None):
        self.sequence_number += 1
        self.events.append({"seq": self.sequence_number, "t": round(self.time, 2), "origin": origin,
                            "detail": detail, "kind": kind, "request": request})
        del self.events[:-300]

    # ---------------------------------------------------------------- topology
    def is_closed(self, tag):
        return self.breakers[tag].closed

    def utility_bus(self):
        return self.available["utility"] and self.is_closed("Q1")

    def drive_running(self, number):
        feeder = "Q1-2" if number == 1 else "Q1-1"
        return self.utility_bus() and self.is_closed(feeder) and self.available[f"drive{number}"]

    def synchronized(self):
        """Scripted synchronism check across a source breaker."""
        return self.micro_live() and self.sync_timer >= R.SYNC_S - EPS

    def black_start_ready(self):
        return self.soc >= R.SOC_BLACK_START - EPS

    def soc_low(self):
        return self.soc <= R.SOC_BLACK_START + EPS

    def ups_on_battery(self):
        return not self.feeder_supplied(R.ESSENTIAL) and self.ups_kwh > EPS

    def ups_low(self):
        return self.ups_kwh <= R.UPS_LOW_KWH

    def fuel_low(self):
        return self.fuel <= R.DG_FUEL_LOW_L

    def mg_sets(self):
        """Number of motor-generator sets connected and producing."""
        if self.lockouts["micro_bus"]:
            return 0
        return (int(self.drive_running(1) and self.is_closed("Q2C"))
                + int(self.drive_running(2) and self.is_closed("Q2B")))

    def bess_ready(self):
        return self.available["bess"] and self.soc > R.SOC_CUTOFF + EPS

    def bess_connected(self):
        return self.is_closed("Q2D") and self.bess_ready() and not self.lockouts["micro_bus"]

    def dg_connected(self):
        return self.is_closed("Q2E") and self.dg_state == "running" and not self.lockouts["micro_bus"]

    def micro_live(self):
        return self.forming is not None

    def pv_connected(self):
        return self.micro_live() and self.is_closed("Q2A") and self.available["pv"]

    def transformer_path(self):
        return self.utility_bus() and self.is_closed("Q1-3") and not self.lockouts["transformer"]

    def load_via_utility(self):
        return self.transformer_path() and self.is_closed("Q3") and not self.lockouts["load_bus"]

    def load_via_micro(self):
        return self.micro_live() and self.is_closed("Q2-1") and not self.lockouts["load_bus"]

    def load_live(self):
        return self.load_via_utility() or self.load_via_micro()

    def feeder_supplied(self, tag):
        return self.load_live() and self.is_closed(tag)

    def essential_supplied(self):
        return self.feeder_supplied(R.ESSENTIAL) or self.ups_kwh > EPS

    # ---------------------------------------------------------------- demand
    def ups_recharge(self):
        return R.UPS_RECHARGE_KW if self.ups_kwh < R.UPS_KWH - EPS else 0.0

    def feeder_demand(self, tag):
        kw = R.LOADS[tag][0]
        return kw + (self.ups_recharge() if tag == R.ESSENTIAL else 0.0)

    def load_bus_demand(self):
        if not self.load_live():
            return 0.0
        return sum(self.feeder_demand(t) for t in R.FEEDERS if self.is_closed(t))

    def micro_demand(self):
        if not self.micro_live():
            return 0.0
        total = R.LOADS["Q2"][0] if self.is_closed("Q2") else 0.0
        if self.load_via_micro():
            total += self.load_bus_demand()
        return total

    def forming_rating(self):
        """(continuous, short-term, largest step) of the grid-forming source."""
        if self.forming == "BESS":
            limit = self.limits["BESS"]
            return R.BESS_KW * limit, R.BESS_SHORT_KW * limit, float("inf")
        if self.forming == "DG1":
            limit = self.limits["GENSET"]
            return R.DG_KW * limit, R.DG_SHORT_KW * limit, R.DG_STEP_KW * limit
        if self.forming == "MG":
            kw = R.MG_SET_KW * self.mg_sets()
            return kw, kw, float("inf")
        return 0.0, 0.0, 0.0

    def pickup_block(self, tags, recharge=None):
        """Pickup rule for closing one load, or for energizing several at once."""
        if self.forming is None or not tags:
            return ""
        continuous, short, step = self.forming_rating()
        if recharge is None:
            recharge = self.ups_recharge()
        recharge = recharge if R.ESSENTIAL in tags else 0.0
        running = sum(R.LOADS[t][0] for t in tags) + recharge
        pickup = sum(R.LOADS[t][0] * R.LOADS[t][1] for t in tags) + recharge
        present = self.micro_demand()
        if present + pickup > short + EPS:
            return f"Pickup {present + pickup:.1f} kW exceeds {self.forming} short-term {short:.1f} kW"
        if present + running > continuous + EPS:
            return f"Load {present + running:.1f} kW exceeds {self.forming} continuous {continuous:.1f} kW"
        if pickup > step + EPS:
            return f"Pickup step {pickup:.1f} kW exceeds {self.forming} step limit {step:.1f} kW"
        return ""

    def reserve_only(self):
        return self.forming == "BESS" and self.soc <= R.SOC_BLACK_START + EPS

    # ---------------------------------------------------------------- permissives
    def _confirmed_open(self, tag):
        b = self.breakers[tag]
        return b.open and (b.pending is None or not b.pending["close"])

    def close_block(self, tag):
        """Reason a close is not permitted now, or an empty string."""
        micro_zone = ("Q2-1", "Q2", "Q2A", "Q2B", "Q2C", "Q2D", "Q2E")
        load_zone = ("Q3", "Q2-1", *R.FEEDERS)
        if tag == "Q1A":
            return "G3 parallel operation is excluded from the training model"
        if tag in load_zone and self.lockouts["load_bus"]:
            return "Load-bus lockout"
        if tag in micro_zone and self.lockouts["micro_bus"]:
            return "Microgrid-bus lockout"
        if tag in ("Q1-3", "Q3") and self.lockouts["transformer"]:
            return "Transformer lockout"
        if tag in ("Q1-1", "Q1-2") and not self.available["drive2" if tag == "Q1-1" else "drive1"]:
            return "Motor trip not cleared"
        if tag == "Q3":
            if not self._confirmed_open("Q2-1"):
                return "Q2-1 is not confirmed open"
            if not self.transformer_path():
                return "Transformer path unavailable. Check Q1 and Q1-3."
            if self.load_live():
                return "Load bus is not dead"
            total = sum(self.feeder_demand(t) for t in R.FEEDERS if self.is_closed(t))
            if total > R.TRANSFORMER_KW + EPS:
                return f"Connected load {total:.1f} kW exceeds the transformer limit"
        if tag == "Q2-1":
            if not self._confirmed_open("Q3"):
                return "Q3 is not confirmed open"
            if not self.micro_live():
                return "Microgrid has no online grid-forming source"
            if self.load_live():
                return "Load bus is not dead"
            if not self.is_closed(R.EARTH):
                return "NE1 is not closed"
            return self.energize_block()
        if tag in R.SOURCE_BREAKERS:
            return self._source_block(tag)
        if tag == "Q2A" and not self.available["pv"]:
            return "PV unavailable"
        if tag in R.LOADS:
            return self.load_capacity_block(tag)
        return ""

    def load_capacity_block(self, tag):
        """Capacity and pickup permission for closing one load."""
        on_micro = self.micro_live() if tag == "Q2" else self.load_via_micro()
        if on_micro:
            if self.reserve_only() and tag != R.ESSENTIAL:
                return "BESS reserve: essential services only"
            return self.pickup_block([tag])
        if tag != "Q2" and self.load_via_utility():
            if self.load_bus_demand() + self.feeder_demand(tag) > R.TRANSFORMER_KW + EPS:
                return "Transformer capacity limit"
        return ""

    def energize_block(self, recharge=None):
        """Whether the microgrid can pick up every feeder already closed on the load bus."""
        closed = [t for t in R.FEEDERS if self.is_closed(t)]
        if self.reserve_only() and any(t != R.ESSENTIAL for t in closed):
            return "BESS reserve: essential services only"
        return self.pickup_block(closed, recharge)

    def dead_bus_load_block(self):
        """A source must not pick up connected load as it energizes a dead bus."""
        if self.is_closed("Q2-1") and any(self.is_closed(t) for t in R.FEEDERS):
            return "Dead-bus close rejected: load feeders are closed through Q2-1"
        if self.is_closed("Q2"):
            return "Dead-bus close rejected: Q2 is closed"
        return ""

    def _source_block(self, tag):
        if tag == "Q2D" and not self.bess_ready():
            return "Battery unavailable or at discharge cut-off"
        if tag == "Q2E" and self.dg_state != "running":
            return "DG1 is not running"
        if tag in ("Q2B", "Q2C"):
            number = 1 if tag == "Q2C" else 2
            if not self.drive_running(number):
                return f"G{number} is not running (M{number} drive unavailable)"
        if not self.micro_live():
            if not self.is_closed(R.EARTH):
                return "NE1 is open: no earth reference for a dead-bus close"
            if self.dead_bus_load_block():
                return self.dead_bus_load_block()
            if tag == "Q2D" and self.soc < R.SOC_BLACK_START - EPS:
                return f"SOC below black-start minimum {R.SOC_BLACK_START:.0f} %"
            return ""
        if tag == "Q2E" and self.forming == "MG":
            return "DG1 parallel operation with the utility-driven sets is excluded"
        if tag in ("Q2B", "Q2C") and self.forming == "DG1":
            return "Motor-generator parallel operation with DG1 is excluded"
        if self.sync_timer < R.SYNC_S - EPS:
            return "Synchronism check not yet satisfied"
        return ""

    def open_block(self, tag):
        if tag == R.EARTH and self.micro_live():
            return "NE1 must stay closed while the microgrid bus is energized"
        return ""

    # ---------------------------------------------------------------- commands
    def command(self, tag, close, who="operator"):
        """Request an operation. Returns (accepted, reason or request id)."""
        if tag not in self.breakers:
            return False, "Unknown device"
        b = self.breakers[tag]
        verb = "close" if close else "open"
        if b.position == (CLOSED if close else OPEN) and not self.in_progress(tag):
            return True, None
        remote = tag in self.remote_tags
        if self.in_progress(tag):
            reason = "Command already in progress"
        elif remote:
            reason = self.supervisory_block(tag) if close else ""
        else:
            reason = self.close_block(tag) if close else self.open_block(tag)
        if reason:
            self.log(tag, f"{verb.title()} rejected for {who}: {reason}", "rejected")
            return False, reason
        self.request_number += 1
        request = self.request_number
        b.pending = {"close": close, "elapsed": 0.0, "who": who, "request": request, "awaiting": remote}
        self.log(tag, f"{verb.title()} requested by {who}" + (" over MMS" if remote else ""), "command", request)
        if remote:
            self.awaiting_result[request] = (tag, 0.0)
            self.remote.operate(tag, close, request)
        return True, request

    def in_progress(self, tag):
        return self.breakers[tag].pending is not None or any(t == tag for t, _ in self.awaiting_result.values())

    def supervisory_block(self, tag):
        """Capacity permission stays with the supervisor; the IED owns the bay interlocks."""
        if tag in R.LOADS:
            return self.load_capacity_block(tag)
        if tag in R.SOURCE_BREAKERS and not self.micro_live():
            return self.dead_bus_load_block()
        if tag == "Q2-1":
            return self.energize_block()
        if tag == "Q3":
            total = sum(self.feeder_demand(t) for t in R.FEEDERS if self.is_closed(t))
            if total > R.TRANSFORMER_KW + EPS:
                return f"Connected load {total:.1f} kW exceeds the transformer limit"
        return ""

    def field_operate(self, tag, close):
        """An IED drives its mechanism. Returns False if the plant cannot accept it."""
        if tag not in self.remote_tags:
            return False
        b = self.breakers[tag]
        p = b.pending
        if p is None:
            if b.position == (CLOSED if close else OPEN):
                return True
            # No supervisor request behind it: another MMS client commanded the IED.
            self.request_number += 1
            b.pending = {"close": close, "elapsed": 0.0, "who": "IED", "request": self.request_number,
                         "awaiting": False}
            self.log(tag, f"{'Close' if close else 'Open'} driven by the IED on its own: automatic action or another client",
                     "command", self.request_number)
            return True
        if p.get("awaiting") and p["close"] == close:
            p["awaiting"], p["elapsed"] = False, 0.0
            return True
        return False

    def remote_result(self, request, ok, text):
        """MMS command termination, or a rejection, for a supervisor request."""
        entry = self.awaiting_result.pop(request, None)
        if entry is None:
            return
        b = self.breakers[entry[0]]
        p = b.pending
        if p is not None and p["request"] == request and p.get("awaiting"):
            b.pending = None
            if not ok:
                b.failure = f"IED: {text}"
        if ok:
            self.log(b.tag, "IED command termination: positive", "feedback", request)
        else:
            b.failure = f"IED: {text}"
            self.log(b.tag, f"IED rejected or failed the command: {text}", "rejected", request)

    def trip(self, tag, cause):
        """Protective opening. Dominates any command in flight."""
        b = self.breakers[tag]
        if b.pending is not None and not b.pending["close"] and not b.pending.get("awaiting"):
            return
        if b.pending is not None:
            self.log(tag, "Close superseded by trip", "protection", b.pending["request"])
            b.pending = None
        if b.open:
            return
        self.request_number += 1
        b.pending = {"close": False, "elapsed": 0.0, "who": "protection", "request": self.request_number}
        self.log(tag, f"Trip: {cause}", "protection", self.request_number)

    def take_forming(self, source):
        """Hand the grid-forming role to a connected source."""
        if self.mg_sets():
            return False
        ready = {"DG1": self.dg_connected(), "BESS": self.bess_connected()}
        if not ready.get(source):
            return False
        if self.forming != source:
            self.forming = source
            self.log(source, "Took the grid-forming role", "state")
        return True

    # ---------------------------------------------------------------- genset
    def dg_start(self):
        if self.dg_state in ("running", "starting"):
            return
        if self.dg_state == "cooldown":
            self.dg_state = "running"
        else:
            self.dg_state, self.dg_timer = "starting", 0.0
        self.log("DG1", "Start commanded", "command")

    def dg_stop(self):
        if self.is_closed("Q2E"):
            return False
        if self.dg_state == "running":
            self.dg_state, self.dg_timer = "cooldown", 0.0
            self.log("DG1", "Cooldown started", "state")
        elif self.dg_state in ("starting", "failed"):
            self.dg_state = "stopped"
            self.log("DG1", "Stopped", "state")
        return True

    # ---------------------------------------------------------------- scenario inputs
    def set_available(self, key, value):
        if key not in self.available:
            raise ValueError(f"Unknown condition {key}")
        value = bool(value)
        if self.available[key] == value:
            return
        self.available[key] = value
        self.log(key, "Available" if value else "Unavailable", "scenario")
        if not value and key in ("drive1", "drive2"):
            number = key[-1]
            for tag in (("Q1-2", "Q2C") if number == "1" else ("Q1-1", "Q2B")):
                # With a DER IED, it opens the generator breaker itself on GOOSE from MOTOR.
                if tag in ("Q2B", "Q2C") and tag in self.remote_tags:
                    continue
                self.trip(tag, f"M{number} motor trip")
        if not value and key == "bess":
            self.trip("Q2D", "BESS inverter trip")
        self._update_forming()

    def set_power_limit(self, name, fraction):
        """A Modbus equipment power-limit setpoint (0.0-1.0, fraction of rating)."""
        if name not in self.limits:
            raise ValueError(f"Unknown equipment {name}")
        fraction = max(0.0, min(1.0, float(fraction)))
        if abs(self.limits[name] - fraction) < EPS:
            return
        self.limits[name] = fraction
        self.log(name, f"Modbus power limit set to {fraction * 100:.1f} %", "scenario")

    def inject_fault(self, zone):
        if zone not in self.faults:
            raise ValueError(f"Unknown fault zone {zone}")
        self.faults[zone] = True
        if self.bus_protection and zone in self.zone_resets:
            # BUSPROT must see the fault and trip the zone over GOOSE.
            self.log(zone, "Fault applied", "protection")
            return
        self.lockouts[zone] = True
        self.log(zone, "Fault: zone tripped and locked out", "protection")
        tripped = {"load_bus": ("Q3", "Q2-1", *R.FEEDERS),
                   "micro_bus": ("Q2-1", "Q2", "Q2A", "Q2B", "Q2C", "Q2D", "Q2E"),
                   "transformer": ("Q1-3", "Q3")}[zone]
        for tag in tripped:
            self.trip(tag, f"{zone} fault")
        self._update_forming()

    def zone_operated(self, zone):
        """BUSPROT's lockout relay has operated."""
        if not self.lockouts[zone]:
            self.lockouts[zone] = True
            self.log(zone, "BUSPROT lockout operated", "protection")
            self._update_forming()

    def clear_fault(self, zone):
        if zone not in self.faults:
            raise ValueError(f"Unknown fault zone {zone}")
        self.faults[zone] = False
        self.log(zone, "Fault cause cleared; lockout still latched", "scenario")

    def reset_lockout(self, zone):
        if zone not in self.lockouts:
            raise ValueError(f"Unknown lockout {zone}")
        boundary = {"load_bus": ("Q3", "Q2-1", *R.FEEDERS),
                    "micro_bus": ("Q2-1", "Q2", "Q2A", "Q2B", "Q2C", "Q2D", "Q2E"),
                    "transformer": ("Q1-3", "Q3")}[zone]
        reason = ""
        if self.faults[zone]:
            reason = "Fault cause is still present"
        elif not all(self._confirmed_open(t) for t in boundary):
            reason = "Not every zone breaker is confirmed open"
        if reason:
            self.log(zone, f"Lockout reset rejected: {reason}", "rejected")
            return False, reason
        self.lockouts[zone] = False
        if zone in self.zone_resets:
            self.zone_resets[zone] += 1
        self.log(zone, "Lockout reset", "state")
        return True, ""

    def set_breaker_behaviour(self, tag, delay=None, fail_mode=None):
        if fail_mode not in (None, "stuck", "intermediate"):
            raise ValueError("fail_mode must be stuck, intermediate or empty")
        b = self.breakers[tag]
        if delay is not None:
            b.delay = max(0.0, min(float(delay), 10.0))
        b.fail_mode = fail_mode
        self.log(tag, f"Mechanism: delay {b.delay:.1f} s, fault {fail_mode or 'none'}", "scenario")

    # ---------------------------------------------------------------- time
    def step(self, dt=0.1):
        self.time += dt
        self._step_breakers(dt)
        for request, (tag, age) in list(self.awaiting_result.items()):
            self.awaiting_result[request] = (tag, age + dt)
            if age + dt > R.IED_RESPONSE_S:
                self.remote_result(request, False, "no response")
        self._step_genset(dt)
        self._update_forming()
        ready_to_sync = self.micro_live()
        self.sync_timer = self.sync_timer + dt if ready_to_sync else 0.0
        self._dispatch(dt)
        self._update_forming()
        for zone, live in (("load_bus", self.load_live()), ("micro_bus", self.micro_live())):
            self.uncleared[zone] = self.uncleared[zone] + dt if self.faults[zone] and live else 0.0
            if self.uncleared[zone] > R.FAULT_CLEAR_S and f"{zone}_fault_uncleared" not in self.violations:
                self.violations.append(f"{zone}_fault_uncleared")
                self.log(zone, "Bus fault not cleared: no bus protection action", "alarm")
        if not self.essential_supplied():
            if self.essential_lost_s == 0.0:
                self.log("UPS", "Essential services supply lost", "alarm")
            self.essential_lost_s += dt
        if self.is_closed("Q3") and self.is_closed("Q2-1") and "incomer_overlap" not in self.violations:
            self.violations.append("incomer_overlap")
            self.log("plant", "Q3 and Q2-1 are closed together", "alarm")

    def _step_breakers(self, dt):
        for b in self.breakers.values():
            p = b.pending
            if p is None or p.get("awaiting"):
                continue
            p["elapsed"] += dt
            if b.fail_mode == "intermediate":
                b.position = INTERMEDIATE
            if b.fail_mode is None and p["elapsed"] >= b.delay - EPS and p["elapsed"] <= R.FEEDBACK_TIMEOUT_S + EPS:
                if p["close"]:
                    # Permissives are checked again at the moment of closing.
                    b.pending = None
                    reason = "" if b.tag in self.remote_tags else self.close_block(b.tag)
                    if reason:
                        b.failure = reason
                        self.log(b.tag, f"Close abandoned: {reason}", "rejected", p["request"])
                        continue
                    dead_bus = not self.micro_live()
                    b.position = CLOSED
                    if dead_bus and b.tag == "Q2D":
                        self.forming = "BESS"
                    elif dead_bus and b.tag == "Q2E":
                        self.forming = "DG1"
                else:
                    b.pending = None
                    b.position = OPEN
                b.failure = None
                self.log(b.tag, f"{'Closed' if b.closed else 'Open'} confirmed by feedback", "feedback", p["request"])
                self._update_forming()
            elif p["elapsed"] >= R.FEEDBACK_TIMEOUT_S - EPS:
                b.pending = None
                b.failure = f"{'Close' if p['close'] else 'Open'} feedback timeout"
                self.log(b.tag, b.failure, "alarm", p["request"])

    def _step_genset(self, dt):
        self.dg_timer += dt
        if self.dg_state == "starting" and self.dg_timer >= R.DG_START_S - EPS:
            failed = self.dg_start_fails or self.fuel <= EPS
            self.dg_state = "failed" if failed else "running"
            self.log("DG1", "Start failed" if failed else "Running and ready", "alarm" if failed else "state")
        elif self.dg_state == "cooldown" and self.dg_timer >= R.DG_COOLDOWN_S - EPS:
            self.dg_state = "stopped"
            self.log("DG1", "Stopped", "state")

    def _update_forming(self):
        previous = self.forming
        if self.mg_sets():
            new = "MG"
        elif previous == "DG1" and self.dg_connected():
            new = "DG1"
        elif previous == "BESS" and self.bess_connected():
            new = "BESS"
        elif previous == "DG1" and self.bess_connected():
            new = "BESS"          # following inverter takes over from a lost genset
        elif previous == "BESS" and self.dg_connected():
            new = "DG1"
        elif previous is None and self.time == 0.0:
            new = "BESS" if self.bess_connected() else "DG1" if self.dg_connected() else None
        else:
            new = None            # loss of the utility-driven sets collapses the bus
        if new != previous:
            self.forming = new
            if self.time > 0.0:
                self.log("microgrid bus", f"Grid-forming source: {new or 'none (bus dead)'}", "state")

    def _dispatch(self, dt):
        """Active-power balance, energy integration and overload protection."""
        load = self.micro_demand()
        pv_available = R.PV_KW * self.limits["DER"] if self.pv_connected() else 0.0
        wanted = R.BESS_CHARGE_KW if (self.bess_connected() and self.soc < R.SOC_CEILING - EPS) else 0.0
        power = {"mg": 0.0, "bess": 0.0, "dg": 0.0, "pv": 0.0}
        if self.forming == "BESS":
            power["pv"] = min(pv_available, load + wanted)
            power["bess"] = load - power["pv"]
        elif self.forming in ("DG1", "MG"):
            rating = self.forming_rating()[0]
            charge = min(wanted, max(0.0, rating + pv_available - load))
            floor = R.DG_MIN_KW if self.forming == "DG1" else 0.0
            power["pv"] = min(pv_available, max(0.0, load + charge - floor))
            source = load + charge - power["pv"]
            power["dg" if self.forming == "DG1" else "mg"] = source
            power["bess"] = -charge
        self.power = power

        if power["bess"] > 0:
            self.soc -= power["bess"] / R.BESS_EFFICIENCY * dt / 3600 / R.BESS_KWH * 100
        else:
            self.soc = min(max(self.soc, R.SOC_CEILING), self.soc - power["bess"] * dt / 3600 / R.BESS_KWH * 100)
        self.soc = max(0.0, self.soc)
        if self.is_closed("Q2D") and self.soc <= R.SOC_CUTOFF + EPS:
            self.trip("Q2D", "BESS discharge cut-off")

        if self.feeder_supplied(R.ESSENTIAL):
            self.ups_kwh = min(R.UPS_KWH, self.ups_kwh + R.UPS_RECHARGE_KW * dt / 3600)
        else:
            self.ups_kwh = max(0.0, self.ups_kwh - R.LOADS[R.ESSENTIAL][0] * dt / 3600)

        if power["dg"] > 0:
            self.fuel = max(0.0, self.fuel - power["dg"] * R.DG_L_PER_KWH * dt / 3600)
        if self.fuel <= EPS and self.dg_state == "running":
            self.dg_state = "failed"
            self.log("DG1", "Out of fuel", "alarm")
            self.trip("Q2E", "DG1 out of fuel")

        continuous, short, _ = self.forming_rating()
        output = {"BESS": power["bess"], "DG1": power["dg"], "MG": power["mg"]}.get(self.forming, 0.0)
        self.over_cont = self.over_cont + dt if output > continuous + EPS else 0.0
        self.over_short = self.over_short + dt if output > short + EPS else 0.0
        if self.over_cont >= R.OVERLOAD_TRIP_S or self.over_short >= R.SHORT_TRIP_S:
            tags = {"BESS": ("Q2D",), "DG1": ("Q2E",), "MG": ("Q2B", "Q2C")}.get(self.forming, ())
            for tag in tags:
                self.trip(tag, f"{self.forming} overload")
            self.over_cont = self.over_short = 0.0

    # ---------------------------------------------------------------- view
    def snapshot(self):
        breakers = {}
        for tag, b in self.breakers.items():
            breakers[tag] = {
                "name": R.DEVICES[tag], "position": b.position, "failure": b.failure,
                "pending": None if b.pending is None else ("close" if b.pending["close"] else "open"),
                "block": "" if b.closed or tag in self.remote_tags else self.close_block(tag),
                "ied": tag in self.remote_tags,
                "delay": b.delay, "failMode": b.fail_mode,
            }
        continuous = self.forming_rating()[0]
        source = ("Utility transformer" if self.load_via_utility() else
                  "Microgrid" if self.load_via_micro() else "De-energized")
        return {
            "time": round(self.time, 1), "lineup": self.lineup, "breakers": breakers,
            "available": dict(self.available), "lockouts": dict(self.lockouts), "faults": dict(self.faults),
            "bus": {"utility": self.utility_bus(), "micro": self.micro_live(), "load": self.load_live(),
                    "transformerPath": self.transformer_path(), "viaUtility": self.load_via_utility(),
                    "viaMicro": self.load_via_micro()},
            "running": {"m1": self.drive_running(1), "m2": self.drive_running(2), "pv": self.pv_connected()},
            "forming": self.forming, "source": source,
            "demand": {"load": round(self.load_bus_demand(), 2), "micro": round(self.micro_demand(), 2)},
            "capacity": R.TRANSFORMER_KW if self.load_via_utility() else continuous if self.load_via_micro() else 0.0,
            "power": {k: round(v, 2) for k, v in self.power.items()},
            "bess": {"soc": round(self.soc, 2)},
            "ups": {"kwh": round(self.ups_kwh, 3), "capacity": R.UPS_KWH,
                    "onBattery": not self.feeder_supplied(R.ESSENTIAL) and self.ups_kwh > EPS},
            "dg": {"state": self.dg_state, "fuel": round(self.fuel, 2), "startFails": self.dg_start_fails},
            "essential": {"supplied": self.essential_supplied(), "lostSeconds": round(self.essential_lost_s, 1)},
            "violations": list(self.violations),
            "events": self.events[-60:][::-1],
        }
