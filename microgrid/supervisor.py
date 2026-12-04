"""Single owner of automated switching: outage recovery, return, transfer and shedding.

Sequences are generators advanced once per simulation step. Each step issues
commands and waits for confirmed feedback. Any failure holds the sequence where
it is; there is no automatic fallback. In Increment 2 onwards the plant calls
here are replaced by MMS clients.
"""
from . import ratings as R
from .plant import EPS


class Hold(Exception):
    pass


class Supervisor:
    def __init__(self, plant):
        self.plant = plant
        self.reset()

    def reset(self, auto=True):
        self.auto = auto
        self.name = None
        self.step_text = "Idle"
        self.status = "idle"        # idle, running, held, done
        self.reason = ""
        self.alarms = []
        self._sequence = None
        self._outage_timer = 0.0
        self._utility_healthy = R.UTILITY_RETURN_S if self.plant.utility_bus() else 0.0
        self._armed = self.plant.load_live()

    @property
    def busy(self):
        return self.status == "running"

    def _log(self, detail, kind="supervisor"):
        self.plant.log("supervisor", detail, kind)

    def _alarm(self, text):
        if text not in self.alarms:
            self.alarms.append(text)
            self._log(text, "alarm")

    # ---------------------------------------------------------------- requests
    def start(self, name, **args):
        if self.busy:
            return False, "Another sequence is running"
        if self.status == "held":
            return False, "Acknowledge the held sequence first"
        factory = {"outage": self._outage, "return": self._return, "transfer": self._transfer}.get(name)
        if factory is None:
            return False, "Unknown sequence"
        if name == "return" and self._utility_healthy < R.UTILITY_RETURN_S - EPS:
            return False, f"Utility must be healthy for {R.UTILITY_RETURN_S:.0f} s ({self._utility_healthy:.0f} s so far)"
        if name == "return" and not self.plant.is_closed("Q2-1"):
            return False, "Return applies when the load bus is on the microgrid incomer"
        if name == "transfer":
            target = args.get("target")
            reason = self.transfer_block(target)
            if reason:
                return False, reason
        self.name, self.status, self.reason = name, "running", ""
        self._sequence = factory(**args)
        self._log(f"Sequence '{name}' started")
        return True, ""

    def abort(self):
        if self.busy:
            self._finish("held", "Aborted by operator")

    def acknowledge(self):
        if self.status in ("held", "done"):
            self.status, self.name, self.step_text, self.reason = "idle", None, "Idle", ""
            self.alarms.clear()
            self._outage_timer = 0.0
            self._armed = self.plant.load_live()
            self._log("Sequence state acknowledged")

    def transfer_block(self, target):
        if target not in ("Q3", "Q2-1"):
            return "Transfer target must be Q3 or Q2-1"
        p = self.plant
        if p.is_closed(target):
            return f"{target} is already closed"
        if p.lockouts["load_bus"]:
            return "Load-bus lockout"
        if target == "Q3" and not p.transformer_path():
            return "Transformer path unavailable"
        if target == "Q2-1":
            if not p.micro_live():
                return "Microgrid has no online grid-forming source"
            # Check before opening Q3. The UPS will need recharging after the break.
            return p.energize_block(recharge=R.UPS_RECHARGE_KW)
        total = sum(R.LOADS[t][0] for t in R.FEEDERS if p.is_closed(t))
        if total + R.UPS_RECHARGE_KW > R.TRANSFORMER_KW + EPS:
            return "Connected load exceeds the transformer limit"
        return ""

    # ---------------------------------------------------------------- time
    def step(self, dt):
        p = self.plant
        self._utility_healthy = self._utility_healthy + dt if p.utility_bus() else 0.0
        if p.load_live():
            self._armed = True
        lost = self._armed and not p.utility_bus() and not p.load_live()
        self._outage_timer = self._outage_timer + dt if lost else 0.0
        if self.auto and self.status in ("idle", "done") and self._outage_timer >= R.OUTAGE_CONFIRM_S - EPS:
            self.status = "idle"
            self._armed = False
            self.start("outage")
        if self.busy:
            try:
                next(self._sequence)
            except StopIteration:
                self._finish("done", "")
            except Hold as hold:
                self._finish("held", str(hold))
        else:
            self._manage_load()

    def _finish(self, status, reason):
        self.status, self.reason, self._sequence = status, reason, None
        if status == "held":
            self.step_text = f"Held at: {self.step_text}"
            self._alarm(f"Sequence '{self.name}' held: {reason}")
        else:
            self.step_text = "Complete"
            self._log(f"Sequence '{self.name}' complete")

    def _manage_load(self):
        """Capacity shortfall: shed one load at a time and wait for its feedback."""
        p = self.plant
        if not p.micro_live() or any(p.breakers[t].pending for t in R.SHED_ORDER):
            return
        continuous = p.forming_rating()[0]
        output = {"BESS": p.power["bess"], "DG1": p.power["dg"], "MG": p.power["mg"]}[p.forming]
        reserve = p.reserve_only()
        if not reserve and output <= continuous + EPS:
            return
        for tag in R.SHED_ORDER:
            connected = p.is_closed(tag) and (tag == "Q2" or p.is_closed("Q2-1"))
            if connected and p.breakers[tag].failure is None:
                self._log(f"Shedding {tag}: " + ("BESS reserve" if reserve else "capacity shortfall"), "alarm")
                p.command(tag, False, "supervisor")
                return
        if output > continuous + EPS:
            self._alarm(f"{p.forming} cannot support essential demand")

    # ---------------------------------------------------------------- sequence helpers
    def _describe(self, text):
        self.step_text = text
        self._log(text)

    def _operate(self, tags, close):
        """Command devices and wait until every one is confirmed."""
        p = self.plant
        wanted = [t for t in tags if p.breakers[t].position != ("closed" if close else "open")]
        for tag in wanted:
            if close and tag in p.remote_tags:
                # Act on the IED's reported permissive. If it never comes, ask anyway
                # so the IED states its reason.
                start = p.time
                while not p.remote.ready(tag, close) and p.time - start < R.IED_READY_S:
                    yield
            accepted, reason = p.command(tag, close, "supervisor")
            if not accepted:
                raise Hold(f"{tag}: {reason}")
        while any(p.in_progress(t) for t in wanted):
            yield
        for tag in wanted:
            if p.breakers[tag].position != ("closed" if close else "open"):
                raise Hold(f"{tag}: {p.breakers[tag].failure or 'position not confirmed'}")
        yield

    def _wait(self, condition, seconds, failure):
        start = self.plant.time
        while not condition():
            if self.plant.time - start > seconds:
                raise Hold(failure)
            yield

    # ---------------------------------------------------------------- sequences
    def _outage(self):
        p = self.plant
        self._describe("1. Utility loss confirmed; checking lockouts")
        if p.lockouts["load_bus"] or p.lockouts["micro_bus"]:
            raise Hold("Bus lockout: investigate before recovery")
        self._describe("2. Isolating incomers, sources and feeders")
        yield from self._operate(["Q3", "Q2-1"], False)
        yield from self._operate(["Q1-1", "Q1-2", "Q2B", "Q2C", "Q2A", "Q2", "Q2D", "Q2E", *R.FEEDERS], False)
        yield from self._wait(lambda: not p.load_live() and not p.micro_live(), 5, "Buses are not confirmed dead")

        self._describe("3. Earthing the microgrid bus and starting DG1")
        yield from self._operate([R.EARTH], True)
        p.dg_start()
        battery_start = p.bess_ready() and p.soc >= R.SOC_BLACK_START - EPS
        if battery_start:
            self._describe("4. BESS energizes the dead microgrid bus")
            yield from self._operate(["Q2D"], True)
        else:
            self._alarm("BESS below black-start requirement: waiting for DG1; UPS carries essential load")
            self._describe("4. DG1 energizes the dead microgrid bus")
            yield from self._wait(lambda: p.dg_state != "starting", R.DG_START_S + 5, "DG1 start timeout")
            if p.dg_state != "running":
                raise Hold("No black-start source: BESS below minimum and DG1 failed")
            yield from self._operate(["Q2E"], True)
        self._describe("5. Energizing the load bus through Q2-1")
        yield from self._operate(["Q2-1"], True)
        self._describe("6. Restoring essential services")
        yield from self._operate([R.ESSENTIAL], True)
        if p.available["pv"]:
            self._describe("7. Admitting PV")
            yield from self._operate(["Q2A"], True)

        if battery_start:
            self._describe("8. Waiting for DG1, then handing over the forming role")
            yield from self._wait(lambda: p.dg_state != "starting", R.DG_START_S + 5, "DG1 start timeout")
            if p.dg_state != "running":
                self._alarm("DG1 failed to start: BESS keeps forming")
                return
            yield from self._wait(lambda: not p.close_block("Q2E"), R.SYNC_S + 5, "DG1 synchronism not achieved")
            yield from self._operate(["Q2E"], True)
            if not p.take_forming("DG1"):
                raise Hold("DG1 could not take the forming role")
        elif p.bess_ready():
            self._describe("8. Connecting BESS to charge")
            yield from self._wait(lambda: not p.close_block("Q2D"), R.SYNC_S + 5, "BESS synchronism not achieved")
            yield from self._operate(["Q2D"], True)

    def _return(self):
        p = self.plant
        self._describe("Return 1. Preparing the transformer path")
        if p.lockouts["load_bus"] or p.lockouts["transformer"]:
            raise Hold("Lockout prevents return to utility")
        yield from self._operate(["Q1-3"], True)
        self._describe("Return 2. UPS carries essential load; opening Q2-1")
        yield from self._operate(["Q2-1"], False)
        yield from self._wait(lambda: not p.load_live(), 5, "Load bus is not confirmed dead")
        yield from self._operate(list(R.FEEDERS), False)
        self._describe("Return 3. Closing Q3")
        yield from self._operate(["Q3"], True)
        self._describe("Return 4. Restoring feeders by priority")
        for tag in R.RESTORE_ORDER:
            yield from self._operate([tag], True)
        self._describe("Return 5. Restoring the normal microgrid lineup")
        yield from self._operate(["Q2", "Q2E"], False)
        yield from self._operate(["Q1-2", "Q1-1"], True)
        for tag in ("Q2C", "Q2B"):
            yield from self._wait(lambda t=tag: not p.close_block(t), R.SYNC_S + 5, f"{tag} permissive not achieved")
            yield from self._operate([tag], True)
        for tag in ("Q2D", "Q2A"):
            if not p.is_closed(tag) and not p.close_block(tag):
                yield from self._operate([tag], True)
        p.dg_stop()

    def _transfer(self, target):
        p = self.plant
        peer = "Q3" if target == "Q2-1" else "Q2-1"
        self._describe(f"Transfer: opening {peer}")
        yield from self._operate([peer], False)
        yield from self._wait(lambda: not p.load_live(), 5, "Load bus is not confirmed dead")
        self._describe(f"Transfer: closing {target}")
        yield from self._operate([target], True)

    def snapshot(self):
        return {"auto": self.auto, "name": self.name, "status": self.status, "step": self.step_text,
                "reason": self.reason, "alarms": list(self.alarms),
                "utilityHealthySeconds": round(min(self._utility_healthy, R.UTILITY_RETURN_S), 1),
                "transfer": {t: self.transfer_block(t) for t in ("Q3", "Q2-1")}}
