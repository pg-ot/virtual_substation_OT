"""Increment 1 exit evidence and the build-spec-v0.2 section 8 tests."""
import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer

from microgrid import ratings as R
from microgrid.lab import Lab
from microgrid.server import Service, make_handler


def closed(lab):
    return tuple(t for t in R.DEVICES if lab.plant.is_closed(t))


def operate(case, lab, tag, close):
    accepted, reason = lab.plant.command(tag, close)
    case.assertTrue(accepted, f"{tag}: {reason}")
    lab.run(0.5)
    case.assertEqual(lab.plant.is_closed(tag), close, f"{tag}: {lab.plant.breakers[tag].failure}")


def outage(lab, seconds=60):
    lab.plant.set_available("utility", False)
    lab.run(seconds)


def island(case, source, soc=90.0):
    """Hand-built island on one forming source, essential feeder open, UPS part-discharged."""
    lab = Lab(auto=False)
    p = lab.plant
    p.set_available("utility", False)
    lab.run(1)
    for tag in ("Q3", "Q2D", "Q2A", "Q2B", "Q2C", "Q1-1", "Q1-2", *R.FEEDERS):
        operate(case, lab, tag, False)
    p.soc, p.ups_kwh = soc, 2.0
    if source == "DG1":
        p.dg_start()
        lab.run(R.DG_START_S + 1)
        operate(case, lab, "Q2E", True)
    else:
        operate(case, lab, "Q2D", True)
    operate(case, lab, "Q2-1", True)
    case.assertEqual(p.forming, source)
    return lab


class Lineups(unittest.TestCase):
    def test_eighteen_breakers(self):
        self.assertEqual(len(R.BREAKERS), 18)

    def test_both_lineups_reset_and_stay_stable(self):
        lab = Lab()
        for name in ("normal", "legacy", "normal"):
            lab.reset(name)
            lab.run(30)
            self.assertEqual(set(closed(lab)), set(R.LINEUPS[name]), name)
            self.assertEqual(lab.supervisor.status, "idle", name)
            self.assertEqual(lab.plant.violations, [])
        lab.reset("normal")
        self.assertEqual(lab.snapshot()["source"], "Utility transformer")
        lab.reset("legacy")
        self.assertEqual(lab.snapshot()["source"], "Microgrid")
        self.assertEqual(lab.snapshot()["demand"]["load"], 17.5)

    def test_reset_is_repeatable(self):
        def trace():
            lab = Lab()
            outage(lab, 90)
            return [(e["t"], e["origin"], e["detail"]) for e in lab.plant.events]
        self.assertEqual(trace(), trace())

    def test_every_breaker_operates_or_shows_inhibit(self):
        for tag in R.BREAKERS:
            lab = Lab(auto=False)
            if tag == "Q1A":
                accepted, reason = lab.plant.command(tag, True)
                self.assertFalse(accepted)
                self.assertIn("excluded", reason)
            elif lab.plant.is_closed(tag):
                operate(self, lab, tag, False)
            else:
                if tag == "Q2-1":
                    # The full 31.5 kW would exceed the 28 kW motor-generator sets.
                    for other in ("Q3", "Q3-1", "Q3-5"):
                        operate(self, lab, other, False)
                if tag == "Q2E":
                    operate(self, lab, "Q2B", False)
                    operate(self, lab, "Q2C", False)
                    lab.plant.set_available("utility", False)
                    operate(self, lab, "Q2D", False)
                    lab.plant.dg_start()
                    lab.run(R.DG_START_S + 1)
                operate(self, lab, tag, True)


class PickupTable(unittest.TestCase):
    def attempt(self, lab, tag, expected, text=""):
        accepted, reason = lab.plant.command(tag, True)
        self.assertEqual(accepted, expected, f"{tag}: {reason}")
        if text:
            self.assertIn(text, reason)
        lab.run(0.5)

    def test_bess(self):
        lab = island(self, "BESS")
        lab.plant.set_available("pv", False)
        self.attempt(lab, "Q3-3", True)
        self.attempt(lab, "Q3-2", True)
        self.attempt(lab, "Q3-1", False, "continuous")
        self.attempt(lab, "Q3-4", True)
        self.attempt(lab, "Q3-5", False)
        self.attempt(lab, "Q2", False)

    def test_dg1(self):
        lab = island(self, "DG1")
        for tag in ("Q3-3", "Q3-2", "Q3-1", "Q3-4"):
            self.attempt(lab, tag, True)
        self.attempt(lab, "Q3-5", False, "short-term")
        self.attempt(lab, "Q2", False, "continuous")

    def test_pv_is_not_credited(self):
        lab = island(self, "BESS")
        operate(self, lab, "Q2A", True)
        self.attempt(lab, "Q3-3", True)
        self.attempt(lab, "Q3-2", True)
        self.attempt(lab, "Q3-1", False)


class PowerLimits(unittest.TestCase):
    """Plant-side effect of the Modbus power-limit setpoint; see microgrid/modbus.py
    for the wire protocol itself, tested separately with pymodbus."""

    def test_default_limits_do_not_change_ratings(self):
        lab = Lab()
        self.assertEqual(lab.plant.limits, {"BESS": 1.0, "DER": 1.0, "GENSET": 1.0})
        self.assertEqual(lab.plant.forming, "MG")
        self.assertEqual(lab.plant.forming_rating(), (R.MG_SET_KW * 2, R.MG_SET_KW * 2, float("inf")))

    def test_genset_limit_scales_its_rating(self):
        lab = island(self, "DG1")
        lab.plant.set_power_limit("GENSET", 0.5)
        continuous, short, step = lab.plant.forming_rating()
        self.assertAlmostEqual(continuous, R.DG_KW * 0.5)
        self.assertAlmostEqual(short, R.DG_SHORT_KW * 0.5)
        self.assertAlmostEqual(step, R.DG_STEP_KW * 0.5)

    def test_bess_limit_scales_its_rating(self):
        lab = island(self, "BESS")
        lab.plant.set_power_limit("BESS", 0.25)
        continuous, short, _ = lab.plant.forming_rating()
        self.assertAlmostEqual(continuous, R.BESS_KW * 0.25)
        self.assertAlmostEqual(short, R.BESS_SHORT_KW * 0.25)

    def test_der_limit_curtails_pv_contribution(self):
        lab = island(self, "BESS")
        operate(self, lab, "Q2A", True)
        operate(self, lab, "Q3-3", True)
        lab.plant.set_power_limit("DER", 0.0)
        lab.run(1)
        self.assertEqual(lab.plant.power["pv"], 0.0)
        lab.plant.set_power_limit("DER", 1.0)
        lab.run(1)
        self.assertGreater(lab.plant.power["pv"], 0.0)

    def test_fraction_is_clamped_and_invalid_name_raises(self):
        lab = Lab()
        lab.plant.set_power_limit("BESS", 5)
        self.assertEqual(lab.plant.limits["BESS"], 1.0)
        lab.plant.set_power_limit("BESS", -5)
        self.assertEqual(lab.plant.limits["BESS"], 0.0)
        with self.assertRaises(ValueError):
            lab.plant.set_power_limit("NOPE", 0.5)

    def test_reset_restores_default_limits(self):
        lab = Lab()
        lab.plant.set_power_limit("GENSET", 0.3)
        lab.reset()
        self.assertEqual(lab.plant.limits, {"BESS": 1.0, "DER": 1.0, "GENSET": 1.0})


class Outage(unittest.TestCase):
    def test_sequence_with_healthy_bess_and_dg1(self):
        lab = Lab()
        lab.plant.set_available("utility", False)
        lost_at = lab.plant.time
        self.assertTrue(lab.run_until(lambda: lab.plant.feeder_supplied("Q3-3"), 30),
                        lab.supervisor.reason)
        self.assertLessEqual(lab.plant.time - lost_at, 30)
        self.assertEqual(lab.plant.forming, "BESS")
        self.assertTrue(lab.run_until(lambda: lab.supervisor.status == "done", 40), lab.supervisor.reason)
        self.assertEqual(lab.plant.forming, "DG1")
        self.assertEqual(lab.plant.essential_lost_s, 0)
        for tag in ("Q3", "Q1A", "Q2B", "Q2C", "Q3-1", "Q3-2", "Q3-4", "Q3-5", "Q2"):
            self.assertFalse(lab.plant.is_closed(tag), tag)
        for tag in ("Q2-1", "Q2D", "Q2E", "Q2A", "Q3-3", "NE1"):
            self.assertTrue(lab.plant.is_closed(tag), tag)
        self.assertEqual(lab.plant.violations, [])

    def test_from_legacy_lineup(self):
        lab = Lab("legacy")
        outage(lab)
        self.assertEqual(lab.supervisor.status, "done", lab.supervisor.reason)
        self.assertEqual(lab.plant.forming, "DG1")
        self.assertEqual(lab.plant.essential_lost_s, 0)

    def test_dg1_start_failure_bess_holds_essential_and_water(self):
        lab = Lab()
        lab.plant.dg_start_fails = True
        lab.plant.set_available("pv", False)
        outage(lab)
        self.assertEqual(lab.supervisor.status, "done", lab.supervisor.reason)
        self.assertEqual(lab.plant.forming, "BESS")
        operate(self, lab, "Q3-2", True)
        lab.run(5400, dt=1.0)
        self.assertTrue(lab.plant.feeder_supplied("Q3-2"), f"SOC {lab.plant.soc:.1f}")
        # Water goes at the 30 % reserve, essential survives to the 20 % cut-off.
        self.assertTrue(lab.run_until(lambda: not lab.plant.is_closed("Q3-2"), 1800, dt=1.0))
        self.assertLessEqual(lab.plant.soc, 30.0)
        self.assertTrue(lab.plant.feeder_supplied("Q3-3"))
        accepted, reason = lab.plant.command("Q3-2", True)
        self.assertFalse(accepted)
        self.assertIn("reserve", reason)
        self.assertTrue(lab.run_until(lambda: not lab.plant.is_closed("Q2D"), 3600, dt=1.0))
        self.assertTrue(lab.plant.essential_supplied(), "UPS is the last reserve")
        lab.run(1500, dt=1.0)
        self.assertFalse(lab.plant.essential_supplied())

    def test_low_bess_dg1_black_start(self):
        lab = Lab()
        lab.plant.soc = 25.0
        outage(lab)
        self.assertEqual(lab.supervisor.status, "done", lab.supervisor.reason)
        self.assertEqual(lab.plant.forming, "DG1")
        self.assertTrue(lab.plant.feeder_supplied("Q3-3"))
        self.assertEqual(lab.plant.essential_lost_s, 0)

    def test_dg1_loss_after_takeover_bess_resumes(self):
        lab = Lab()
        outage(lab)
        lab.plant.fuel = 0.0
        lab.run(5)
        self.assertEqual(lab.plant.forming, "BESS")
        self.assertTrue(lab.plant.feeder_supplied("Q3-3"))

    def test_failed_breaker_holds_sequence(self):
        lab = Lab()
        lab.plant.set_breaker_behaviour("Q3", fail_mode="stuck")
        outage(lab)
        self.assertEqual(lab.supervisor.status, "held")
        self.assertIn("Q3", lab.supervisor.reason)
        self.assertFalse(lab.plant.is_closed("Q2-1"))
        self.assertTrue(lab.plant.essential_supplied(), "UPS covers the hold")


class ReturnAndTransfer(unittest.TestCase):
    def test_return_to_utility_restores_normal_lineup(self):
        lab = Lab()
        outage(lab)
        lab.plant.set_available("utility", True)
        accepted, reason = lab.supervisor.start("return")
        self.assertFalse(accepted)
        self.assertIn("healthy", reason)
        lab.run(R.UTILITY_RETURN_S + 1)
        self.assertTrue(lab.supervisor.start("return")[0])
        lab.run(60)
        self.assertEqual(lab.supervisor.status, "done", lab.supervisor.reason)
        self.assertEqual(set(closed(lab)), set(R.LINEUPS["normal"]))
        self.assertEqual(lab.plant.forming, "MG")
        self.assertEqual(lab.plant.dg_state, "stopped")
        self.assertEqual(lab.plant.essential_lost_s, 0)
        self.assertEqual(lab.plant.violations, [])

    def test_transfer_both_directions(self):
        lab = Lab()
        for target, source in (("Q2-1", "Microgrid"), ("Q3", "Utility transformer")):
            lab.supervisor.acknowledge()
            if target == "Q2-1":
                operate(self, lab, "Q3-1", False)
                operate(self, lab, "Q3-5", False)
            accepted, reason = lab.supervisor.start("transfer", target=target)
            self.assertTrue(accepted, reason)
            lab.run(10)
            self.assertEqual(lab.supervisor.status, "done", lab.supervisor.reason)
            self.assertEqual(lab.snapshot()["source"], source)
            self.assertEqual(lab.plant.violations, [])

    def test_transfer_beyond_capacity_is_refused_before_opening(self):
        lab = Lab()
        accepted, reason = lab.supervisor.start("transfer", target="Q2-1")
        self.assertFalse(accepted)
        self.assertIn("MG", reason)
        self.assertTrue(lab.plant.is_closed("Q3"))

    def test_failed_to_open_blocks_alternate_incomer(self):
        for mode in ("stuck", "intermediate"):
            lab = Lab()
            for tag in ("Q3-1", "Q3-5"):
                operate(self, lab, tag, False)
            lab.plant.set_breaker_behaviour("Q3", fail_mode=mode)
            self.assertTrue(lab.supervisor.start("transfer", target="Q2-1")[0])
            lab.run(10)
            self.assertEqual(lab.supervisor.status, "held", mode)
            accepted, reason = lab.plant.command("Q2-1", True)
            self.assertFalse(accepted)
            self.assertIn("Q3", reason)
            self.assertEqual(lab.plant.violations, [])

    def test_delayed_feedback_within_deadline_succeeds(self):
        lab = Lab()
        lab.plant.set_breaker_behaviour("Q3", delay=1.5)
        lab.plant.command("Q3", False)
        lab.run(1.0)
        self.assertTrue(lab.plant.is_closed("Q3"), "command acceptance is not feedback")
        lab.run(1.0)
        self.assertFalse(lab.plant.is_closed("Q3"))


class InterlocksAndFaults(unittest.TestCase):
    def test_both_incomers_never_close(self):
        lab = Lab()
        self.assertFalse(lab.plant.command("Q2-1", True)[0])

    def test_dead_bus_source_close_rejected_with_feeders_through_q2_1(self):
        lab = Lab("legacy", auto=False)
        for tag in ("Q2A", "Q2B", "Q2C"):
            operate(self, lab, tag, False)
        accepted, reason = lab.plant.command("Q2D", True)
        self.assertFalse(accepted)
        self.assertIn("load feeders", reason)

    def test_dead_bus_close_needs_ne1(self):
        lab = Lab(auto=False)
        lab.plant.set_available("utility", False)
        lab.run(1)
        for tag in ("Q2D", "NE1"):
            operate(self, lab, tag, False)
        lab.plant.dg_start()
        lab.run(R.DG_START_S + 1)
        for tag in ("Q2D", "Q2E"):
            accepted, reason = lab.plant.command(tag, True)
            self.assertFalse(accepted)
            self.assertIn("NE1", reason)

    def test_ne1_cannot_open_on_live_bus(self):
        self.assertFalse(Lab().plant.command("NE1", False)[0])

    def test_battery_below_reserve_blocks_black_start(self):
        lab = Lab(auto=False)
        lab.plant.set_available("utility", False)
        lab.run(1)
        operate(self, lab, "Q2D", False)
        lab.plant.soc = 29.0
        accepted, reason = lab.plant.command("Q2D", True)
        self.assertFalse(accepted)
        self.assertIn("SOC", reason)

    def test_drive_trip_opens_generator_breaker(self):
        lab = Lab()
        lab.plant.set_available("drive1", False)
        lab.run(1)
        self.assertFalse(lab.plant.is_closed("Q2C"))
        self.assertFalse(lab.plant.is_closed("Q1-2"))
        self.assertTrue(lab.plant.is_closed("Q2B"))
        self.assertFalse(lab.plant.command("Q2C", True)[0])

    def test_each_fault_zone_trips_and_locks_out(self):
        zones = {"load_bus": ("Q3", "Q2-1", *R.FEEDERS),
                 "micro_bus": ("Q2-1", "Q2", "Q2A", "Q2B", "Q2C", "Q2D", "Q2E"),
                 "transformer": ("Q1-3", "Q3")}
        for zone, tags in zones.items():
            lab = Lab()
            lab.plant.inject_fault(zone)
            lab.run(5)
            for tag in tags:
                self.assertFalse(lab.plant.is_closed(tag), f"{zone} {tag}")
                self.assertFalse(lab.plant.command(tag, True)[0], f"{zone} {tag}")
            self.assertFalse(lab.plant.reset_lockout(zone)[0])
            lab.plant.clear_fault(zone)
            self.assertTrue(lab.plant.reset_lockout(zone)[0])

    def test_load_bus_fault_does_not_start_recovery(self):
        lab = Lab()
        lab.plant.inject_fault("load_bus")
        lab.run(20)
        self.assertFalse(lab.plant.load_live())
        lab.plant.set_available("utility", False)
        lab.run(20)
        self.assertFalse(lab.plant.load_live())

    def test_trip_dominates_pending_close(self):
        lab = Lab(auto=False)
        operate(self, lab, "Q3-1", False)
        lab.plant.set_breaker_behaviour("Q3-1", delay=1.0)
        lab.plant.command("Q3-1", True)
        lab.run(0.3)
        lab.plant.inject_fault("load_bus")
        lab.run(3)
        self.assertFalse(lab.plant.is_closed("Q3-1"))


class Http(unittest.TestCase):
    def test_loopback_json_only(self):
        service = Service("normal", 1.0)
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(service))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def call(method, path, body=None, headers=None):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            connection.request(method, path, body, headers or {})
            response = connection.getresponse()
            result = response.status, response.read()
            connection.close()
            return result

        json_type = {"Content-Type": "application/json"}
        status, body = call("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["breakers"]), 19)
        self.assertEqual(call("GET", "/")[0], 200)
        close_q1a = json.dumps({"type": "breaker", "tag": "Q1A", "close": True})
        self.assertEqual(call("POST", "/api/request", close_q1a, json_type)[0], 409)
        self.assertEqual(call("POST", "/api/request", close_q1a, {"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(call("POST", "/api/request", "[1]", json_type)[0], 400)
        self.assertEqual(call("GET", "/api/state", headers={"Host": "attacker.example"})[0], 403)


class Requests(unittest.TestCase):
    def test_bad_requests_raise(self):
        lab = Lab()
        for data in ({}, {"type": "breaker", "tag": "Q9", "close": True},
                     {"type": "breaker", "tag": "Q3", "close": "yes"},
                     {"type": "level", "key": "soc", "value": 500}):
            with self.assertRaises(ValueError):
                lab.request(data)


if __name__ == "__main__":
    unittest.main()
