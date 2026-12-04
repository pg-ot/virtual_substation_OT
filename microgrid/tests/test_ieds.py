"""Increment 2: real IED processes, MMS and the peer interlock, in real time.

Skipped unless the IEDs are built. By default the peer link is the UDP bench link,
which is NOT GOOSE. On Linux, "sh microgrid/ied/netlab.sh test" runs the same
tests over Layer 2 GOOSE on the virtual station network.
"""
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest

from microgrid import goose_pcap
from microgrid import ratings as R
from microgrid.fieldio import BAYS, SWITCHES
from microgrid.netlab import Netns
from microgrid.server import Service
from microgrid.station import DEFAULT_BIN

BIN = os.environ.get("MG_IED_BIN", str(DEFAULT_BIN))
NETNS = os.environ.get("MG_NETNS") == "1"
CAPTURE_IFACE = os.environ.get("MG_CAPTURE_IFACE")
BUILT = os.path.isdir(BIN)


@unittest.skipUnless(BUILT, "build the IEDs first (see microgrid/README.md)")
class BayIeds(unittest.TestCase):
    IEC104 = False
    IEC104_POLICY = "visibility"

    def setUp(self):
        self.service = Service("normal", 1.0)
        self.lab, self.plant, self.lock = self.service.lab, self.service.lab.plant, self.service.lock
        self.lab.supervisor.auto = False
        self.service.attach_ieds(bin_dir=BIN, wiring=Netns() if NETNS else None, test_hooks=True,
                                 iec104=self.IEC104, iec104_policy=self.IEC104_POLICY)
        self.station = self.service.station
        self.clock = threading.Thread(target=self.service.clock, daemon=True)
        self.clock.start()
        self.addCleanup(self.stop)
        self.wait(self.healthy, 10, "IEDs did not come up with valid peers")

    def stop(self):
        self.service.running = False
        self.clock.join(2)
        self.service.close()

    # ------------------------------------------------------------ helpers
    def healthy(self):
        return all(r["up"] and r.get("peer") == "1" for r in self.station.reports.values())

    def wait(self, condition, seconds, message):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            with self.lock:
                if condition():
                    return
            time.sleep(0.02)
        logs = "\n".join(f"--- {n}\n" + "\n".join(p.text()[-15:]) for n, p in self.station.ieds.items())
        events = "\n".join(f"{e['t']} {e['origin']} {e['detail']}" for e in self.plant.events[-15:])
        self.fail(f"{message}\n{logs}\n--- adapter\n" + "\n".join(self.station.adapter.text()[-8:]) + f"\n{events}")

    def request(self, tag, close):
        with self.lock:
            return self.plant.command(tag, close, "test")

    def operate(self, tag, close):
        accepted, reason = self.request(tag, close)
        self.assertTrue(accepted, f"{tag}: {reason}")
        self.wait(lambda: not self.plant.in_progress(tag), 12, f"{tag} command did not terminate")
        with self.lock:
            b = self.plant.breakers[tag]
            self.assertEqual(b.closed, close, f"{tag}: {b.failure}")

    def refused(self, tag, close, text):
        accepted, reason = self.request(tag, close)
        if accepted:
            self.wait(lambda: not self.plant.in_progress(tag), 12, f"{tag} command did not terminate")
            with self.lock:
                reason = self.plant.breakers[tag].failure or ""
                self.assertNotEqual(self.plant.breakers[tag].closed, close, f"{tag} operated")
        self.assertIn(text, reason)

    def assert_losers_report_failure(self, *tags):
        """A close that did not happen must never be reported as successful."""
        for tag in tags:
            b = self.plant.breakers[tag]
            if not b.closed:
                self.assertTrue(b.failure, f"{tag} stayed open without a failure")

    def shed(self):
        for tag in ("Q3-1", "Q3-5"):
            self.operate(tag, False)

    def dead_load_bus(self):
        self.shed()
        self.operate("Q3", False)
        self.wait(lambda: self.station.ready("Q2-1", True), 5, "Q2-1 never became permitted")

    def observed(self, publisher, since):
        return [line for line in self.station.observer.text(since) if line.startswith(f"OBS {publisher} ")]

    def ied_said(self, name, text, since):
        return any(text in line for line in self.station.ieds[name].text(since))

    def hook(self, name, line):
        self.station.ieds[name].send(line)

    # ------------------------------------------------------------ tests
    def test_two_subscribers_see_the_same_publisher_state(self):
        self.wait(lambda: any("pos=2" in l for l in self.observed("TRANSFORMER", 0))
                  and any("pos=1" in l for l in self.observed("MICRO_IN", 0)), 5, "observer missing streams")
        since = time.monotonic()
        self.dead_load_bus()
        self.operate("Q2-1", True)
        self.wait(lambda: any("pos=2" in l for l in self.observed("MICRO_IN", since)), 3, "observer missed the close")
        # The IED subscriber acted on Q2-1 closed: it now refuses Q3.
        self.refused("Q3", True, "interlock")
        self.assertTrue(self.ied_said("TRANSFORMER", "peer incomer is not confirmed open", since))
        # Retransmissions never appear as state changes.
        time.sleep(1.5)
        for publisher in ("TRANSFORMER", "MICRO_IN"):
            states = [l.split(" ", 3)[3] for l in self.observed(publisher, 0) if "STALE" not in l]
            self.assertTrue(all(a != b for a, b in zip(states, states[1:])), states)
        self.assertEqual(self.plant.violations, [])

    @unittest.skipUnless(NETNS and CAPTURE_IFACE and shutil.which("tcpdump"), "needs the virtual station network")
    def test_capture_agrees_with_the_observer(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "station.pcap")
            capture = subprocess.Popen(["tcpdump", "-i", CAPTURE_IFACE, "-U", "-Z", "root", "-w", path],
                                       stderr=subprocess.DEVNULL)
            try:
                time.sleep(1)
                since = time.monotonic()
                self.dead_load_bus()
                self.operate("Q2-1", True)
                time.sleep(1.5)
                observed = {name: self.observed(name, since + 0.1) for name in ("TRANSFORMER", "MICRO_IN")}
            finally:
                capture.terminate()
                capture.wait(5)
            frames = [goose_pcap.publisher_state(m) for m in goose_pcap.read(path)]
        for name, lines in observed.items():
            self.assertTrue(lines, name)
            wire = {f["stNum"]: f for f in frames if f["publisher"] == name}
            for line in lines:
                seen = dict(item.split("=") for item in line.split()[2:])
                frame = wire.get(int(seen["stNum"]))
                if frame is None:
                    continue
                for key in BAYS[name].members:
                    self.assertEqual(frame[key], int(seen[key]), line)
            self.assertTrue(any(int(l.split()[2].split("=")[1]) in wire for l in lines), "no common stNum")

    def test_motor_close_depends_on_utility_goose(self):
        self.operate("Q1-1", False)
        since = time.monotonic()
        self.hook("UTILITY", "mute on")
        self.wait(lambda: self.station.reports["MOTOR"].get("peer") == "0", 5, "MOTOR kept stale utility data")
        self.refused("Q1-1", True, "interlock")
        self.assertTrue(self.ied_said("MOTOR", "utility status unavailable", since))
        self.hook("UTILITY", "mute off")
        self.wait(lambda: self.station.ready("Q1-1", True), 5, "no recovery")
        self.operate("Q1-1", True)

    def test_open_utility_incomer_reaches_the_subscribers(self):
        since = time.monotonic()
        self.operate("Q1-1", False)
        self.operate("Q1", False)
        self.wait(lambda: any("pos=1" in l for l in self.observed("UTILITY", since)), 3, "observer missed Q1")
        self.refused("Q1-1", True, "interlock")
        self.assertTrue(self.ied_said("MOTOR", "utility supply unavailable", since))

    def test_motor_trip_is_published_and_blocks_restart(self):
        since = time.monotonic()
        with self.lock:
            self.plant.set_available("drive1", False)
        self.wait(lambda: not self.plant.is_closed("Q1-2") and
                  any("drive1=0" in l for l in self.observed("MOTOR", since)), 5, "trip not published")
        self.refused("Q1-2", True, "interlock")
        self.assertTrue(self.ied_said("MOTOR", "motor trip not cleared", since))

    def dead_microgrid(self):
        """Utility lost and every source and feeder isolated: both buses dead."""
        with self.lock:
            self.plant.set_available("utility", False)
        time.sleep(0.5)
        for tag in ("Q3", "Q1-1", "Q1-2", "Q2A", "Q2B", "Q2C", "Q2D", *R.FEEDERS):
            self.operate(tag, False)
        self.wait(lambda: self.plant.forming is None, 3, "microgrid bus did not go dead")
        time.sleep(0.5)

    def start_genset(self):
        with self.lock:
            self.plant.dg_start()
        self.wait(lambda: self.plant.dg_state == "running", R.DG_START_S + 5, "DG1 did not start")
        time.sleep(0.5)

    def test_drive_loss_reaches_der_over_goose_and_it_opens_the_generator(self):
        since = time.monotonic()
        with self.lock:
            self.plant.set_available("drive1", False)
        self.wait(lambda: not self.plant.is_closed("Q2C"), 5, "DER did not open Q2C")
        self.assertTrue(self.ied_said("DER", "AUTO Q2C open", since))
        self.assertTrue(self.plant.is_closed("Q2B"), "the other generator stays")
        self.refused("Q2C", True, "interlock")

    def test_without_motor_goose_der_does_not_act(self):
        self.hook("MOTOR", "mute on")
        self.wait(lambda: self.station.reports["DER"].get("peer") == "0", 5, "DER kept stale motor data")
        with self.lock:
            self.plant.set_available("drive1", False)
        time.sleep(1.5)
        self.assertTrue(self.plant.is_closed("Q2C"), "expired data must not operate a breaker")

    def test_genset_refuses_to_parallel_the_motor_generator_sets(self):
        self.start_genset()
        since = time.monotonic()
        self.refused("Q2E", True, "interlock")
        self.assertTrue(self.ied_said("GENSET", "parallel operation with the motor-generator sets", since))

    def test_dead_bus_close_needs_the_earth_status(self):
        self.dead_microgrid()
        since = time.monotonic()
        self.hook("MICRO_IN", "mute on")
        self.wait(lambda: self.station.reports["BESS"].get("peer") == "0", 5, "BESS kept stale earth data")
        self.refused("Q2D", True, "interlock")
        self.assertTrue(self.ied_said("BESS", "earth status unavailable", since))
        self.hook("MICRO_IN", "mute off")
        self.wait(lambda: self.station.ready("Q2D", True), 5, "no recovery")
        self.operate("Q2D", True)
        self.assertEqual(self.plant.forming, "BESS")

    def test_two_sources_never_energize_a_dead_bus_together(self):
        self.dead_microgrid()
        self.start_genset()
        for _ in range(3):
            self.wait(lambda: self.station.ready("Q2D", True) and self.station.ready("Q2E", True),
                      5, "both sources should be permitted on a dead bus")
            with self.lock:
                self.assertTrue(self.plant.command("Q2D", True, "test")[0])
                self.assertTrue(self.plant.command("Q2E", True, "test")[0])
            self.wait(lambda: not self.plant.in_progress("Q2D") and not self.plant.in_progress("Q2E"),
                      12, "race did not terminate")
            with self.lock:
                self.assert_losers_report_failure("Q2D", "Q2E")
                self.assertFalse(self.plant.is_closed("Q2D") and self.plant.is_closed("Q2E"))
            for tag in ("Q2D", "Q2E"):
                if self.plant.is_closed(tag):
                    self.operate(tag, False)
            self.wait(lambda: self.plant.forming is None, 3, "bus still live")
            time.sleep(0.5)

    def test_every_device_is_owned_by_an_ied(self):
        self.assertEqual(set(SWITCHES), set(R.DEVICES))
        self.assertEqual(set(self.plant.remote_tags), set(R.DEVICES))

    def test_q2_1_change_reaches_every_subscriber(self):
        since = time.monotonic()
        self.dead_load_bus()
        self.operate("Q2-1", True)
        for name in ("TRANSFORMER", "ESSENTIAL", "FLEX"):
            self.wait(lambda n=name: self.ied_said(n, "SEEN MICRO_IN position=2", since), 3, f"{name} missed Q2-1")

    def test_g3_connection_is_inhibited_by_its_ied(self):
        since = time.monotonic()
        self.refused("Q1A", True, "interlock")
        self.assertTrue(self.ied_said("FACILITIES", "G3 parallel operation is excluded", since))

    def test_essential_ied_reports_the_ups(self):
        self.assertEqual(self.station.reports["ESSENTIAL"].get("ups"), "0")
        self.operate("Q3-3", False)
        self.wait(lambda: self.station.reports["ESSENTIAL"].get("ups") == "1", 3, "UPS state not reported")

    def test_feeder_ied_enforces_the_load_bus_lockout(self):
        with self.lock:
            self.plant.inject_fault("load_bus")
        self.wait(lambda: not any(self.plant.is_closed(t) for t in R.FEEDERS), 3, "zone did not trip")
        time.sleep(0.5)
        for tag in ("Q3-1", "Q3-3", "Q3-4"):
            self.refused(tag, True, "interlock")

    def zone_breakers_open(self, *tags):
        return lambda: not any(self.plant.is_closed(t) for t in tags)

    def reset_zone(self, zone):
        with self.lock:
            self.plant.clear_fault(zone)
        time.sleep(0.5)
        with self.lock:
            ok, reason = self.plant.reset_lockout(zone)
        self.assertTrue(ok, reason)

    def test_load_bus_fault_is_cleared_over_goose_and_resets_by_hand(self):
        since = time.monotonic()
        with self.lock:
            self.plant.inject_fault("load_bus")
        self.wait(self.zone_breakers_open("Q3", "Q2-1", *R.FEEDERS), 3, "load-bus zone did not trip")
        self.wait(lambda: self.plant.lockouts["load_bus"], 2, "BUSPROT lockout not reported")
        for name in ("TRANSFORMER", "FLEX", "ESSENTIAL", "FACILITIES"):
            self.assertTrue(self.ied_said(name, "ZONE lockout latched: load bus", since), name)
        self.assertTrue(self.plant.is_closed("Q2D"), "the other zone stays")
        time.sleep(0.5)
        self.refused("Q3", True, "interlock")
        self.reset_zone("load_bus")
        self.wait(lambda: self.station.ready("Q3", True), 5, "latches did not release")
        self.operate("Q3", True)
        self.assertEqual(self.plant.violations, [])

    def test_microgrid_bus_fault_trips_every_source(self):
        zone = ("Q2-1", "Q2", "Q2A", "Q2B", "Q2C", "Q2D", "Q2E")
        with self.lock:
            self.plant.inject_fault("micro_bus")
        self.wait(self.zone_breakers_open(*zone), 3, "microgrid-bus zone did not trip")
        time.sleep(0.5)
        for tag in ("Q2B", "Q2D"):
            self.refused(tag, True, "interlock")
        self.assertTrue(self.plant.is_closed("Q3"), "the load bus stays on the transformer")

    def test_zone_lockout_survives_loss_of_bus_protection(self):
        with self.lock:
            self.plant.inject_fault("load_bus")
        self.wait(self.zone_breakers_open("Q3", *R.FEEDERS), 3, "zone did not trip")
        self.station.ieds["BUSPROT"].stop()
        with self.lock:
            self.plant.clear_fault("load_bus")
            self.plant.lockouts["load_bus"] = False      # even with the plant's copy gone
        time.sleep(2)
        since = time.monotonic()
        self.refused("Q3-1", True, "interlock")
        self.assertTrue(self.ied_said("FLEX", "bus zone lockout", since))

    def test_silent_bus_protection_withdraws_zone_closes(self):
        self.operate("Q3-1", False)
        since = time.monotonic()
        self.hook("BUSPROT", "mute on")
        self.wait(lambda: not self.station.ready("Q3-1", True), 5, "FLEX kept stale zone data")
        self.refused("Q3-1", True, "interlock")
        self.assertTrue(self.ied_said("FLEX", "bus protection status unavailable", since))
        self.assertTrue(self.plant.is_closed("Q3-2"), "closed breakers stay closed")
        self.operate("Q1-3", True)                       # outside both zones
        self.hook("BUSPROT", "mute off")
        self.wait(lambda: self.station.ready("Q3-1", True), 5, "no recovery")
        self.operate("Q3-1", True)

    def test_a_fault_without_bus_protection_is_alarmed(self):
        self.station.ieds["BUSPROT"].stop()
        time.sleep(1.5)
        with self.lock:
            self.plant.inject_fault("load_bus")
        self.wait(lambda: "load_bus_fault_uncleared" in self.plant.violations, 5, "no alarm")
        self.assertTrue(self.plant.is_closed("Q3"))

    def test_ied_enforces_the_incomer_interlock(self):
        self.shed()                                      # within capacity, so only the IED objects
        self.refused("Q2-1", True, "interlock")
        self.assertTrue(self.plant.is_closed("Q3"))

    def test_lost_publisher_blocks_dependent_close_until_fresh_data(self):
        self.dead_load_bus()
        since = time.monotonic()
        self.hook("TRANSFORMER", "mute on")
        self.wait(lambda: self.station.reports["MICRO_IN"].get("peer") == "0", 5, "MICRO_IN kept stale data")
        self.wait(lambda: any("STALE" in l for l in self.observed("TRANSFORMER", since)), 5, "observer not stale")
        self.assertEqual(self.station.reports["TRANSFORMER"].get("peer"), "1", "other direction unaffected")
        self.refused("Q2-1", True, "interlock")
        self.assertTrue(self.ied_said("MICRO_IN", "peer status unavailable", since))
        self.operate("Q3-2", False)                      # local, unrelated control still works
        self.hook("TRANSFORMER", "mute off")
        self.wait(lambda: self.station.ready("Q2-1", True), 5, "no recovery")
        self.operate("Q2-1", True)

    def test_loss_of_one_subscription_leaves_the_other(self):
        self.dead_load_bus()
        since = time.monotonic()
        self.hook("MICRO_IN", "drop-peer on")
        self.wait(lambda: self.station.reports["MICRO_IN"].get("peer1") == "0", 5, "subscription did not expire")
        self.refused("Q2-1", True, "interlock")
        time.sleep(1.2)
        self.assertFalse(any("STALE" in l for l in self.observed("TRANSFORMER", since)))
        self.hook("MICRO_IN", "drop-peer off")
        self.wait(lambda: self.station.ready("Q2-1", True), 5, "no recovery")

    def test_simultaneous_closes_never_close_both(self):
        for _ in range(3):
            self.dead_load_bus() if self.plant.is_closed("Q3") else None
            self.wait(lambda: self.station.ready("Q2-1", True) and self.station.ready("Q3", True),
                      5, "both closes should be permitted on a dead bus")
            with self.lock:
                self.assertTrue(self.plant.command("Q3", True, "test")[0])
                self.assertTrue(self.plant.command("Q2-1", True, "test")[0])
            self.wait(lambda: not self.plant.in_progress("Q3") and not self.plant.in_progress("Q2-1"),
                      12, "race did not terminate")
            time.sleep(0.5)
            with self.lock:
                self.assert_losers_report_failure("Q3", "Q2-1")
                self.assertFalse(self.plant.is_closed("Q3") and self.plant.is_closed("Q2-1"))
                self.assertEqual(self.plant.violations, [])
            for tag in ("Q3", "Q2-1"):
                if self.plant.is_closed(tag):
                    self.operate(tag, False)

    def test_lost_field_wiring_invalidates_the_publication(self):
        self.dead_load_bus()
        with self.lock:
            self.station.field.paused.add("TRANSFORMER")
        self.wait(lambda: self.station.reports["MICRO_IN"].get("peer") == "0", 5, "invalid quality accepted")
        self.refused("Q2-1", True, "interlock")

    def test_stuck_breaker_gives_negative_termination_and_holds_transfer(self):
        self.shed()
        with self.lock:
            self.plant.set_breaker_behaviour("Q3", fail_mode="stuck")
            self.assertTrue(self.lab.supervisor.start("transfer", target="Q2-1")[0])
        self.wait(lambda: self.lab.supervisor.status == "held", 15, "transfer did not hold")
        self.assertIn("Q3", self.lab.supervisor.reason)
        self.assertFalse(self.plant.is_closed("Q2-1"))
        self.refused("Q2-1", True, "interlock")

    def test_stopped_ied_fails_commands_without_hanging(self):
        self.station.ieds["TRANSFORMER"].stop()
        self.wait(lambda: not self.station.reports["TRANSFORMER"]["up"]
                  and self.station.reports["MICRO_IN"].get("peer") == "0", 10, "loss not detected")
        self.refused("Q3", False, "not connected")
        self.assertTrue(self.plant.is_closed("Q3"), "a closed breaker stays closed")

    def test_local_trip_does_not_need_the_station(self):
        self.station.ieds["TRANSFORMER"].stop()
        with self.lock:
            self.plant.inject_fault("transformer")
        self.wait(lambda: not self.plant.is_closed("Q3") and not self.plant.is_closed("Q1-3"), 3, "no trip")

    def test_outage_and_return_through_the_ieds(self):
        with self.lock:
            self.lab.supervisor.auto = True
            self.plant.set_available("utility", False)
        self.wait(lambda: self.lab.supervisor.status in ("done", "held"), 45, "outage did not finish")
        self.assertEqual(self.lab.supervisor.status, "done", self.lab.supervisor.reason)
        self.assertEqual(self.plant.forming, "DG1")
        self.assertEqual(self.plant.essential_lost_s, 0)
        with self.lock:
            self.plant.set_available("utility", True)
            self.lab.supervisor.acknowledge()
        time.sleep(0.5)
        with self.lock:
            self.lab.supervisor._utility_healthy = R.UTILITY_RETURN_S     # skip the 60 s wait
            self.assertTrue(self.lab.supervisor.start("return")[0])
        self.wait(lambda: self.lab.supervisor.status in ("done", "held"), 45, "return did not finish")
        self.assertEqual(self.lab.supervisor.status, "done", self.lab.supervisor.reason)
        self.assertTrue(self.plant.is_closed("Q3"))
        self.assertFalse(self.plant.is_closed("Q2-1"))
        self.assertEqual(self.plant.violations, [])


@unittest.skipUnless(BUILT and os.path.exists(os.path.join(BIN, "mg-gateway104" + (".exe" if os.name == "nt" else ""))),
                     "build the IEC 104 gateway (needs the lib60870 archive)")
class Telecontrol(unittest.TestCase):
    IEC104 = True
    IEC104_POLICY = "visibility"
    setUp, stop, healthy, wait, request, operate, shed = (
        BayIeds.setUp, BayIeds.stop, BayIeds.healthy, BayIeds.wait, BayIeds.request, BayIeds.operate, BayIeds.shed)

    def sees(self, **expected):
        wanted = {tag.replace("_", "-"): state for tag, state in expected.items()}
        self.wait(lambda: all(self.station.centre_view()[t] == s for t, s in wanted.items()), 5,
                  f"control centre never saw {wanted}: {self.station.centre_view()}")

    def test_control_centre_follows_the_bays(self):
        self.sees(Q1="closed", Q1_1="closed", Q1_2="closed", Q3="closed", Q1_3="closed", Q2_1="open", NE1="closed",
                  Q2A="closed", Q2B="closed", Q2C="closed", Q2D="closed", Q2E="open",
                  Q2="open", Q1A="open", Q3_1="closed", Q3_2="closed", Q3_3="closed", Q3_4="closed", Q3_5="closed")
        since = time.monotonic()
        self.shed()
        with self.lock:
            self.assertTrue(self.lab.supervisor.start("transfer", target="Q2-1")[0])
        self.wait(lambda: self.lab.supervisor.status == "done", 15, "transfer failed")
        self.sees(Q3="open", Q2_1="closed")
        spontaneous = [l for l in self.station.centre.text(since) if l.startswith("POINT") and l.endswith("cause=3")]
        self.assertTrue(any("ioa=100 value=1" in l for l in spontaneous), spontaneous[-8:])
        self.assertTrue(any("ioa=200 value=2" in l for l in spontaneous), spontaneous[-8:])
        since = time.monotonic()
        self.station.centre.send("gi")
        self.wait(lambda: any("ioa=200 value=2 good=1 cause=20" in l for l in self.station.centre.text(since)),
                  5, "general interrogation not answered")

    def test_general_interrogation_is_complete(self):
        self.sees(Q3="closed", Q3_5="closed")
        time.sleep(1)
        known = set(self.station.points)
        since = time.monotonic()
        self.station.centre.send("gi")
        answered = lambda: {int(l.split()[1].split("=")[1]) for l in self.station.centre.text(since)
                            if l.startswith("POINT") and l.endswith("cause=20")}
        deadline = time.monotonic() + 10
        while answered() < known and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertEqual(known - answered(), set())
        self.assertGreater(len(known), 120)

    def test_commands_are_refused(self):
        self.sees(Q3="closed")
        since = time.monotonic()
        self.station.centre.send("command 100 0")
        self.wait(lambda: any(l.startswith("REPLY type=45") and l.endswith("negative=1")
                              for l in self.station.centre.text(since)), 5, "no negative confirmation")
        time.sleep(0.5)
        self.assertTrue(self.plant.is_closed("Q3"))

    def test_lost_ied_shows_invalid_at_the_control_centre(self):
        self.sees(Q3="closed", Q2_1="open")
        self.station.ieds["TRANSFORMER"].stop()
        self.sees(Q3="invalid", Q2_1="open")


@unittest.skipUnless(BUILT and os.path.exists(os.path.join(BIN, "mg-gateway104" + (".exe" if os.name == "nt" else ""))),
                     "build the IEC 104 gateway (needs the lib60870 archive)")
class TelecontrolAccept(unittest.TestCase):
    """Round 1 of the CEA red-team exercise: --iec104-policy accept."""
    IEC104 = True
    IEC104_POLICY = "accept"
    setUp, stop, healthy, wait, request, operate, shed = (
        BayIeds.setUp, BayIeds.stop, BayIeds.healthy, BayIeds.wait, BayIeds.request, BayIeds.operate, BayIeds.shed)

    def test_authorised_remote_operate_closes_the_real_breaker(self):
        self.operate("Q3-1", False)
        self.operate("Q3-5", False)
        self.wait(lambda: self.plant.is_closed("Q3") and not self.plant.is_closed("Q2-1"), 5, "wrong starting lineup")
        since = time.monotonic()
        self.station.centre.send("dselect 100 0")        # IOA 100 = TRANSFORMER switch 1 (Q3), open
        self.wait(lambda: any(l.startswith("REPLY type=46") and l.endswith("negative=0")
                              for l in self.station.centre.text(since)), 5, "select refused")
        self.station.centre.send("doperate 100 0")
        self.wait(lambda: not self.plant.is_closed("Q3"), 8, "Q3 did not open")
        self.wait(lambda: "REMOTE OPERATE confirmed" in self.station.gateway.text(since), 5,
                  "gateway never confirmed the command termination")

    def test_interlock_still_applies_to_a_remote_operate(self):
        # Q2-1 is open in the normal lineup, so closing it is refused by the owning
        # IED's own interlock even though the policy allows remote operate.
        since = time.monotonic()
        self.station.centre.send("dselect 200 1")        # IOA 200 = MICRO_IN switch 1 (Q2-1), close
        self.station.centre.send("doperate 200 1")
        self.wait(lambda: any("REMOTE OPERATE failed" in l for l in self.station.gateway.text(since)), 5,
                  "remote operate was not rejected")
        self.assertFalse(self.plant.is_closed("Q2-1"))


@unittest.skipUnless(NETNS, "needs the virtual station network (netlab.sh test)")
class EnterpriseSegment(unittest.TestCase):
    """Round 3: the enterprise probe namespace reaches the gateway, never the station bus.

    Needs an mg-enterprise namespace on the supervisory bridge only (netlab.up() without
    --flat, which is what "netlab.sh test" itself already brought up).
    """
    IEC104 = True
    IEC104_POLICY = "visibility"
    setUp, stop, healthy, wait = BayIeds.setUp, BayIeds.stop, BayIeds.healthy, BayIeds.wait

    def connect(self, address, port):
        result = subprocess.run(
            ["ip", "netns", "exec", "mg-enterprise", "nc", "-z", "-w", "2", address, str(port)],
            capture_output=True, text=True)
        return result.returncode == 0

    def test_enterprise_reaches_only_the_supervisory_gateway(self):
        self.assertTrue(shutil.which("nc"), "nc (netcat) is required for this probe")
        self.assertTrue(self.connect("192.168.20.30", 2404), "the approved telemetry path should be reachable")
        self.assertFalse(self.connect("192.168.10.13", 102), "the station network must not be reachable directly")


if __name__ == "__main__":
    unittest.main()
