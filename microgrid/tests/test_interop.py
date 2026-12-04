"""Checks with tools that share no code with the lab: iec61850bean and tshark.

Skipped unless the IEDs are built and:
  MG_BEAN_LIBS  folder holding the iec61850bean jars (enables the MMS client check)
  MG_TSHARK     path to tshark (enables dissection of MG_CAPTURE_DIR captures)
  MG_CAPTURE_DIR folder of .pcap files (GOOSE from netlab.sh test)
"""
import glob
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

from microgrid.fieldio import BAYS
from microgrid.ied.scl.generate import IEDS
from microgrid.server import Service
from microgrid.station import DEFAULT_BIN

SOURCE = Path(__file__).with_name("interop") / "BeanCheck.java"
LIBS = os.environ.get("MG_BEAN_LIBS")
TSHARK = os.environ.get("MG_TSHARK")
CAPTURES = os.environ.get("MG_CAPTURE_DIR")
BUILT = os.path.isdir(os.environ.get("MG_IED_BIN", str(DEFAULT_BIN)))


@unittest.skipUnless(LIBS and BUILT and shutil.which("javac"), "set MG_BEAN_LIBS and build the IEDs")
class IndependentMmsClient(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.classpath = os.pathsep.join(glob.glob(os.path.join(LIBS, "*.jar")))
        subprocess.run(["javac", "--release", "8", "-d", cls.directory.name, "-cp", cls.classpath, str(SOURCE)],
                       check=True)

    def setUp(self):
        self.service = Service("normal", 1.0)
        self.service.lab.supervisor.auto = False
        self.service.attach_ieds(bin_dir=os.environ.get("MG_IED_BIN", str(DEFAULT_BIN)), test_hooks=True)
        clock = threading.Thread(target=self.service.clock, daemon=True)
        clock.start()

        def stop():
            self.service.running = False
            clock.join(2)
            self.service.close()
        self.addCleanup(stop)
        deadline = time.monotonic() + 10
        while not all(r.get("peer") == "1" for r in self.service.station.reports.values()):
            self.assertLess(time.monotonic(), deadline, "IEDs not ready")
            time.sleep(0.05)

    def start_capture(self, host, port):
        """Capture the client's MMS association on loopback, if tshark can."""
        if not TSHARK:
            return None
        path = os.path.join(self.directory.name, f"mms-{host}.pcapng")
        interface = r"\Device\NPF_Loopback" if os.name == "nt" else "lo"
        process = subprocess.Popen([TSHARK, "-i", interface, "-f", f"host {host} and tcp port {port}", "-w", path],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
        self.assertIsNone(process.poll(), "tshark could not capture on loopback")
        self.addCleanup(lambda: process.poll() is None and (process.kill(), process.wait(10)))
        return process, path

    def dissect(self, capture, port, selected):
        process, path = capture
        time.sleep(1)
        process.terminate()
        process.wait(10)
        decode = ["-d", f"tcp.port=={port},tpkt"]

        def rows(display_filter, *extra):
            result = subprocess.run([TSHARK, "-r", path, *decode, "-Y", display_filter, *extra],
                                    capture_output=True, text=True, check=True)
            return [line for line in result.stdout.splitlines() if line.strip()]

        self.assertTrue(rows("mms"), "no MMS dissected")
        self.assertEqual(rows("_ws.malformed || _ws.expert.severity >= error"), [])
        items = " ".join(rows("mms", "-T", "fields", "-e", "mms.itemId"))
        # A refused select never reaches Oper; the direct-operate probe is always on CSWI2.
        self.assertIn(f"{selected}$CO$Pos$SBOw", items)
        self.assertIn("CSWI2$CO$Pos$Oper", items)
        print(f"tshark: {len(rows('mms'))} MMS PDUs, {len(rows('mms.informationReport_element'))} "
              "information reports, no malformed or error items")

    def run_client(self, ied, operable, blocked):
        host, port = self.service.station.mms[ied]
        # Dissection is checked on the two incomer IEDs; others are only exercised.
        capture = self.start_capture(host, port) if ied in ("TRANSFORMER", "MICRO_IN") else None
        result = subprocess.run(
            ["java", "-cp", self.classpath + os.pathsep + self.directory.name, "BeanCheck",
             host, str(port), ied, operable, blocked], capture_output=True, text=True, timeout=60)
        checks = [line for line in result.stdout.splitlines() if line.startswith("CHECK ")]
        print("\n" + ied + "\n" + "\n".join(checks))
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])
        self.assertTrue(checks)
        if capture:
            self.dissect(capture, port, "CSWI2" if ied == "TRANSFORMER" else "CSWI1")  # switch selected

    def test_transformer_ied(self):
        self.run_client("TRANSFORMER", "CSWI2", "-")

    def test_every_other_ied_serves_an_independent_client(self):
        for ied in self.service.station.mms:
            if ied not in ("TRANSFORMER", "MICRO_IN") and BAYS[ied].tags:      # BUSPROT has no switch
                with self.subTest(ied):
                    self.run_client(ied, "CSWI1", "-")

    def test_micro_incomer_ied_refuses_interlocked_close(self):
        # Q3 is closed in the normal lineup, so Q2-1 must be refused.
        self.run_client("MICRO_IN", "CSWI2", "CSWI1")

    def test_clock_skew_hook_is_visible_in_the_reported_timestamp(self):
        # The log-correlation exercise: inject a wrong clock on one IED and confirm it
        # actually reaches a timestamp an independent client reads over MMS.
        self.service.station.ieds["TRANSFORMER"].send("clock-skew 20000")
        time.sleep(1)
        result = subprocess.run(
            ["java", "-cp", self.classpath + os.pathsep + self.directory.name, "BeanCheck",
             *self.service.station.mms["TRANSFORMER"][:1], str(self.service.station.mms["TRANSFORMER"][1]),
             "TRANSFORMER", "CSWI2", "-", "clock"], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        line = next(l for l in result.stdout.splitlines() if "clock-skew" in l)
        delta = int(line.split("delta_ms=")[1])
        self.assertGreater(delta, 15000, f"skew not reflected in the reported timestamp: {line}")


@unittest.skipUnless(TSHARK and CAPTURES, "set MG_TSHARK and MG_CAPTURE_DIR")
class WiresharkDissection(unittest.TestCase):
    def fields(self, path, *arguments):
        result = subprocess.run([TSHARK, "-r", path, *arguments], capture_output=True, text=True, check=True)
        return [line for line in result.stdout.splitlines() if line.strip()]

    def test_goose_frames_dissect_without_expert_errors(self):
        paths = glob.glob(os.path.join(CAPTURES, "*goose*.pcap"))
        self.assertTrue(paths, "no GOOSE capture")
        for path in paths:
            rows = self.fields(path, "-Y", "goose", "-T", "fields", "-e", "goose.gocbRef", "-e", "goose.datSet",
                               "-e", "goose.confRev", "-e", "goose.numDatSetEntries", "-e", "goose.appid",
                               "-e", "eth.dst")
            streams = {tuple(r.split("\t")) for r in rows}
            print("\n" + "\n".join(map(str, sorted(streams))))
            self.assertEqual({s[0] for s in streams}, {f"{name}LD0/LLN0$GO$gcbPeer" for name in IEDS if IEDS[name][2]})
            for stream in streams:
                name = stream[0].split("LD0/")[0]
                appid, mac_octet, members = IEDS[name][2]
                self.assertEqual(stream[1], f"{name}LD0/LLN0$Peer")
                self.assertEqual(stream[2], "1")
                self.assertEqual(stream[3], str(2 * len(members)))
                self.assertEqual(int(stream[4], 0), int(appid, 16))
                self.assertEqual(stream[5], f"01:0c:cd:01:00:{mac_octet}")
            self.assertEqual(self.fields(path, "-Y", "_ws.malformed || _ws.expert.severity >= error"), [])


if __name__ == "__main__":
    unittest.main()
