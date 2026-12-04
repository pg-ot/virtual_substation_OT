"""Starts the bay IEDs and connects the plant and supervisor to them.

Wiring decides where devices run. Loopback puts everything on this computer with a
UDP bench peer link that is NOT GOOSE. netlab.Netns (Linux, root) gives every
device its own namespace, MAC and IP, with real Layer 2 GOOSE.
"""
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

from .fieldio import BAYS, SWITCHES, FieldServer

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / "ied" / "models"
DEFAULT_BIN = Path(os.environ.get("MG_IED_BIN") or ROOT.parent / "build" / "microgrid-ied" / "bin")
# Each IED has its own loopback address so all can use the standard MMS port.
MMS_HOSTS = {"TRANSFORMER": "127.0.0.2", "MICRO_IN": "127.0.0.3", "UTILITY": "127.0.0.4", "MOTOR": "127.0.0.5",
             "BESS": "127.0.0.6", "DER": "127.0.0.7", "GENSET": "127.0.0.8",
             "FLEX": "127.0.0.9", "ESSENTIAL": "127.0.0.10", "FACILITIES": "127.0.0.11",
             "BUSPROT": "127.0.0.12"}
MMS_PORT = int(os.environ.get("MG_MMS_PORT", "102"))
IEC104_HOST, IEC104_PORT = "127.0.0.1", 2404


def free_port(kind=socket.SOCK_STREAM):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def require_free(host, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if os.name != "nt":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
        except OSError as error:
            hint = " On Windows another service often holds port 102 (find it with: netstat -ano | findstr :102)." if port == 102 else ""
            raise OSError(f"Cannot use {host}:{port}: {error.strerror or error}.{hint}") from None


class Loopback:
    """Every process on this computer."""
    mode = "bench link (not GOOSE)"
    field_bind = field_host = "127.0.0.1"

    def check_ports(self, iec104):
        for host in MMS_HOSTS.values():
            require_free(host, MMS_PORT)
        if iec104:
            require_free(IEC104_HOST, IEC104_PORT)

    def prefix(self, device):
        return []

    def mms(self, name):
        return MMS_HOSTS[name], MMS_PORT

    def peer_arguments(self):
        ports = {key: free_port(socket.SOCK_DGRAM) for key in (*BAYS, "observer")}
        arguments = {}
        for name, bay in BAYS.items():
            listeners = [other for other, theirs in BAYS.items() if name in theirs.subscribes]
            arguments[name] = ["--bench-listen", str(ports[name])]
            for listener in (*listeners, "observer"):
                arguments[name] += ["--bench-send", f"127.0.0.1:{ports[listener]}"]
        return arguments, ["--bench-listen", str(ports["observer"])]

    def iec104(self):
        """(gateway prefix, listen address, control centre prefix, port)."""
        return [], IEC104_HOST, [], IEC104_PORT


def binary(directory, name):
    path = Path(directory) / (name + (".exe" if os.name == "nt" else ""))
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Build the IEDs first: see microgrid/README.md")
    return str(path)


class Process:
    """A child program speaking one line per message."""

    def __init__(self, arguments, on_line=None):
        self.lines = []
        self.on_line = on_line
        self.guard = threading.Lock()
        self.child = subprocess.Popen(arguments, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True, bufsize=1)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.child.stdout:
            line = line.rstrip("\n")
            with self.guard:
                self.lines.append((time.monotonic(), line))
                del self.lines[:-2000]
            if self.on_line:
                self.on_line(line)

    def text(self, since=0.0):
        with self.guard:
            return [line for at, line in self.lines if at >= since]

    def send(self, line):
        try:
            self.child.stdin.write(line + "\n")
            self.child.stdin.flush()
        except (OSError, ValueError):
            pass

    def stop(self, farewell="quit"):
        self.send(farewell)
        try:
            self.child.wait(3)
        except subprocess.TimeoutExpired:
            self.child.kill()
            self.child.wait()
        self.child.stdout.close()
        try:
            self.child.stdin.close()
        except OSError:
            pass


class Station:
    """Owns field wiring, IED processes, the observer and the supervisor's MMS client."""

    def __init__(self, plant, lock, bin_dir=DEFAULT_BIN, wiring=None, test_hooks=False, iec104=False,
                 iec104_policy="visibility"):
        """iec104_policy (only meaningful with iec104=True): "visibility" refuses every
        remote command but keeps telemetry live (the default); "accept" forwards a
        select-then-operate to the owning IED, as an authorised client would see;
        "disabled" never opens the IEC 104 listener at all, so monitoring is also lost.
        """
        if iec104_policy not in ("visibility", "accept", "disabled"):
            raise ValueError("iec104_policy must be visibility, accept or disabled")
        self.plant, self.lock = plant, lock
        wiring = wiring or Loopback()
        self.mode = wiring.mode
        needed = ["mg-ied", "mg-adapter", "mg-observer"] + (["mg-gateway104", "mg-control104"] if iec104 else [])
        programs = {n: binary(bin_dir, n) for n in needed}
        wiring.check_ports(iec104)
        self.field = FieldServer(plant, lock, wiring.field_bind)
        self.mms = {name: wiring.mms(name) for name in BAYS}
        self.reports = {name: {"up": False} for name in BAYS}
        peers, observer = wiring.peer_arguments()
        commands = {}
        for name in BAYS:
            host, port = self.mms[name]
            commands[name] = [*wiring.prefix(name), programs["mg-ied"], "--name", name,
                              "--model", str(MODELS / f"{name}.cfg"), "--bind", host, "--mms-port", str(port),
                              "--field", f"{wiring.field_host}:{self.field.port}", *peers[name]]
            if test_hooks:
                commands[name].append("--test-hooks")
        self.observer = Process([programs["mg-observer"], *observer])
        self.ieds = {name: Process(arguments) for name, arguments in commands.items()}
        servers = [f"{name}={host}:{port}" for name, (host, port) in self.mms.items()]
        self.adapter = Process([programs["mg-adapter"], *servers], self._adapter_line)
        self.points = {}             # IOA -> (value, good), as the control centre received it
        self.gateway = self.centre = None
        self.iec104_policy = iec104_policy if iec104 else None
        if iec104:
            gateway, listen, centre, port = wiring.iec104()
            self.gateway = Process([*gateway, programs["mg-gateway104"], "--bind", listen,
                                    "--port", str(port), "--policy", iec104_policy, *servers])
            self.centre = Process([*centre, programs["mg-control104"], f"{listen}:{port}"], self._centre_line)
        with lock:
            plant.remote = self
            plant.remote_tags = tuple(SWITCHES)
            plant.bus_protection = True

    def close(self):
        with self.lock:
            self.plant.remote_tags, self.plant.remote = (), None
            self.plant.bus_protection = False
        for process in (self.centre, self.gateway):
            if process:
                process.stop()
        self.adapter.stop("QUIT")
        for process in (*self.ieds.values(), self.observer):
            process.stop()
        self.field.close()

    # called by the plant, with the lock held
    def operate(self, tag, close, request):
        name, index = SWITCHES[tag]
        self.adapter.send(f"OP {request} {name} {index} {int(close)}")

    def ready(self, tag, close):
        name, index = SWITCHES[tag]
        report = self.reports[name]
        return report["up"] and (not close or report.get(f"ena{index}") == "1")

    def _adapter_line(self, line):
        parts = line.split(" ")
        if len(parts) < 2:
            return
        with self.lock:
            if parts[0] in ("UP", "DOWN") and parts[1] in self.reports:
                if parts[0] == "UP":     # the first report can arrive before this line
                    self.reports[parts[1]]["up"] = True
                else:
                    self.reports[parts[1]] = {"up": False}
                self.plant.log(parts[1], f"MMS association {parts[0].lower()}", "state")
            elif parts[0] == "RPT" and parts[1] in self.reports:
                values = dict(item.split("=", 1) for item in parts[2:])
                previous = self.reports[parts[1]].get("peer")
                self.reports[parts[1]] = {"up": True, **values}
                if previous != values.get("peer"):
                    state = "valid" if values.get("peer") == "1" else "unavailable"
                    self.plant.log(parts[1], f"Report: peer subscription {state}", "state")
            elif parts[0] == "RES" and len(parts) >= 3 and parts[1].isdigit():
                self.plant.remote_result(int(parts[1]), parts[2] == "ok", " ".join(parts[3:]))

    def _centre_line(self, line):
        parts = line.split(" ")
        with self.lock:
            if parts[0] == "POINT":
                values = dict(item.split("=") for item in parts[1:])
                self.points[int(values["ioa"])] = (int(values["value"]), values["good"] == "1")
            elif parts[0] == "DISCONNECTED":
                self.points = {ioa: (value, False) for ioa, (value, _) in self.points.items()}

    def centre_view(self):
        """Switch positions as seen by the IEC 104 control centre."""
        names = {0: "intermediate", 1: "open", 2: "closed", 3: "invalid"}
        view = {}
        for tag, (name, index) in SWITCHES.items():
            point = self.points.get(BAYS[name].iec_base + index - 1)
            view[tag] = "no data" if point is None else names[point[0]] if point[1] else "invalid"
        return view

    def snapshot(self):
        return {"mode": self.mode, "ieds": {n: dict(r, field=n in self.field.connected)
                                            for n, r in self.reports.items()},
                "iec104": self.centre_view() if self.centre else None, "iec104Policy": self.iec104_policy}
