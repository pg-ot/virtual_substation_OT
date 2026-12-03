"""Plant and supervisor on one simulation clock, with the request interface."""
from .plant import Plant
from .supervisor import Supervisor
from . import ratings as R

TICK = 0.1


class Lab:
    def __init__(self, lineup="normal", auto=True):
        self.plant = Plant(lineup)
        self.supervisor = Supervisor(self.plant)
        self.supervisor.auto = auto

    def reset(self, lineup="normal", auto=True):
        self.plant.reset(lineup)
        self.supervisor.reset(auto)

    def run(self, seconds, dt=TICK):
        for _ in range(round(seconds / dt)):
            self.plant.step(dt)
            self.supervisor.step(dt)

    def run_until(self, condition, seconds, dt=TICK):
        for _ in range(round(seconds / dt)):
            if condition():
                return True
            self.plant.step(dt)
            self.supervisor.step(dt)
        return condition()

    def snapshot(self):
        return {**self.plant.snapshot(), "supervisor": self.supervisor.snapshot()}

    def request(self, data):
        """Apply one HMI request. Returns (accepted, message). Raises ValueError on bad input."""
        kind = data.get("type")
        p, s = self.plant, self.supervisor
        if kind == "breaker":
            tag, close = data.get("tag"), data.get("close")
            if tag not in R.DEVICES or not isinstance(close, bool):
                raise ValueError("breaker needs a known tag and a boolean close")
            if s.busy:
                return False, "A supervised sequence is in progress"
            accepted, result = p.command(tag, close, "operator")
            return accepted, "" if accepted else result
        if kind == "sequence":
            action = data.get("action")
            if action == "abort":
                s.abort()
                return True, ""
            if action == "acknowledge":
                s.acknowledge()
                return True, ""
            if action == "transfer":
                return s.start("transfer", target=data.get("target"))
            if action in ("outage", "return"):
                return s.start(action)
            raise ValueError("Unknown sequence action")
        if kind == "auto":
            s.auto = bool(data.get("value"))
            p.log("supervisor", f"Automatic outage recovery {'on' if s.auto else 'off'}", "supervisor")
            return True, ""
        if kind == "genset":
            if data.get("action") == "start":
                p.dg_start()
                return True, ""
            if data.get("action") == "stop":
                return (True, "") if p.dg_stop() else (False, "Open Q2E before stopping DG1")
            raise ValueError("Unknown genset action")
        # Scenario inputs (instructor side).
        if kind == "available":
            p.set_available(data.get("key"), data.get("value"))
            return True, ""
        if kind == "fault":
            p.inject_fault(data.get("zone"))
            return True, ""
        if kind == "clear_fault":
            p.clear_fault(data.get("zone"))
            return True, ""
        if kind == "reset_lockout":
            return p.reset_lockout(data.get("zone"))
        if kind == "mechanism":
            if data.get("tag") not in R.DEVICES:
                raise ValueError("Unknown device")
            p.set_breaker_behaviour(data["tag"], data.get("delay"), data.get("failMode") or None)
            return True, ""
        if kind == "dg_start_fails":
            p.dg_start_fails = bool(data.get("value"))
            p.log("DG1", f"Injected start failure {'on' if p.dg_start_fails else 'off'}", "scenario")
            return True, ""
        if kind == "level":
            key, value = data.get("key"), float(data.get("value"))
            limits = {"soc": 100.0, "ups": R.UPS_KWH, "fuel": R.DG_FUEL_L}
            if key not in limits or not 0 <= value <= limits[key]:
                raise ValueError("level needs soc, ups or fuel within range")
            setattr(p, {"soc": "soc", "ups": "ups_kwh", "fuel": "fuel"}[key], value)
            p.log(key, f"Set to {value:g}", "scenario")
            return True, ""
        if kind == "reset":
            lineup = data.get("lineup", "normal")
            if lineup not in R.LINEUPS:
                raise ValueError("Unknown lineup")
            self.reset(lineup, s.auto)
            return True, ""
        raise ValueError("Unknown request type")
