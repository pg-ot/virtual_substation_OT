"""The bay IEDs and their private simulated field wiring (TCP).

Field wiring stands in for auxiliary contacts and trip/close coils. It is
deliberately not an attack surface of the exercise and stays off the station
network.

    IED -> plant: HELLO <ied> | OPERATE <tag> <0|1> | TRIP <tag> | ZONE <bus> (BUSPROT)
    plant -> IED: IN key=value ... (every 100 ms) | REJECT <tag>
"""
import socket
import threading
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class Bay:
    tags: tuple            # switches, in CSWI order
    subscribes: tuple      # GOOSE publishers this IED listens to
    members: tuple         # its own GOOSE dataset, by name; pos* and earth are double positions
    iec_base: int          # IEC 104 information object address base
    inputs: object         # plant -> dict of measured field inputs


def _microgrid(ready, **flags):
    """Field inputs of a source bay on the microgrid bus."""
    flags.setdefault("sync", lambda p: p.synchronized())
    return _inputs(lambda p: p.micro_live(), lambda p: p.load_live(), zone_lockout="micro_bus", ready=ready, flags=flags)


def _inputs(path, loadlive, load_lockout=None, zone_lockout=None, ready=(), flags=None):
    def read(plant):
        values = {"path": int(path(plant)), "loadlive": int(loadlive(plant)),
                  "lockout_load": int(bool(load_lockout) and plant.lockouts[load_lockout]),
                  "lockout_zone": int(bool(zone_lockout) and plant.lockouts[zone_lockout])}
        for number, test in enumerate(ready, 1):
            values[f"ready{number}"] = int(plant.available[test] if isinstance(test, str) else test(plant))
        for key, test in (flags or {}).items():
            values[key] = int(test(plant))
        return values
    return read


# Must match ied/src/bays.hpp and ied/scl/generate.py.
BAYS = {
    "UTILITY": Bay(("Q1",), (), ("pos", "path", "lockout", "pending"), 300,
                   _inputs(lambda p: p.available["utility"], lambda p: p.utility_bus())),
    "MOTOR": Bay(("Q1-1", "Q1-2"), ("UTILITY",), ("pos", "pos2", "drive1", "drive2"), 400,
                 # Q1-1 feeds M2 and Q1-2 feeds M1.
                 _inputs(lambda p: p.utility_bus(), lambda p: p.utility_bus(), ready=("drive2", "drive1"))),
    "TRANSFORMER": Bay(("Q3", "Q1-3"), ("MICRO_IN", "UTILITY", "BUSPROT"), ("pos", "path", "lockout", "pending"), 100,
                       _inputs(lambda p: p.transformer_path(), lambda p: p.load_live(), "load_bus", "transformer")),
    "MICRO_IN": Bay(("Q2-1", "NE1"), ("TRANSFORMER", "MOTOR", "BESS", "DER", "GENSET", "BUSPROT"),
                    ("pos", "path", "lockout", "pending", "earth"), 200,
                    _inputs(lambda p: p.micro_live(), lambda p: p.load_live(), "load_bus", "micro_bus")),
    "BESS": Bay(("Q2D",), ("UTILITY", "MICRO_IN", "DER", "GENSET", "BUSPROT"),
                ("pos", "forming", "reserve", "ready", "pending"), 500,
                _microgrid((lambda p: p.bess_ready(),), blackstart=lambda p: p.black_start_ready(),
                           forming=lambda p: p.forming == "BESS", reserve=lambda p: p.soc_low())),
    "DER": Bay(("Q2A", "Q2B", "Q2C"), ("MOTOR", "MICRO_IN", "BESS", "GENSET", "BUSPROT"),
               ("pos", "pos2", "pos3", "mg", "pending"), 600,
               _microgrid(("pv", lambda p: p.drive_running(2), lambda p: p.drive_running(1)),
                          mg=lambda p: p.mg_sets() > 0)),
    "GENSET": Bay(("Q2E",), ("UTILITY", "MICRO_IN", "BESS", "DER", "BUSPROT"),
                  ("pos", "ready", "forming", "fuel", "pending"), 700,
                  _microgrid((lambda p: p.dg_state == "running",), forming=lambda p: p.forming == "DG1",
                             fuel=lambda p: p.fuel_low())),
    # Load bays publish no GOOSE.
    "FLEX": Bay(("Q2", "Q3-1", "Q3-5"), ("TRANSFORMER", "MICRO_IN", "GENSET", "BUSPROT"), (), 800,
                _inputs(lambda p: p.load_live(), lambda p: p.load_live(), "load_bus", "micro_bus")),
    "ESSENTIAL": Bay(("Q3-2", "Q3-3"), ("TRANSFORMER", "MICRO_IN", "BESS", "BUSPROT"), (), 900,
                     _inputs(lambda p: p.load_live(), lambda p: p.load_live(), "load_bus",
                             flags={"ups_battery": lambda p: p.ups_on_battery(), "ups_low": lambda p: p.ups_low()})),
    "BUSPROT": Bay((), (), ("load", "micro"), 1100,
                   _inputs(lambda p: p.load_live(), lambda p: p.load_live(), "load_bus", "micro_bus",
                           flags={"fault_load": lambda p: p.faults["load_bus"],
                                  "fault_micro": lambda p: p.faults["micro_bus"]})),
    "FACILITIES": Bay(("Q1A", "Q3-4"), ("BUSPROT",), (), 1000,
                      _inputs(lambda p: p.load_live(), lambda p: p.load_live(), "load_bus")),
}
SWITCHES = {tag: (name, index + 1) for name, bay in BAYS.items() for index, tag in enumerate(bay.tags)}
PERIOD = 0.1


def input_line(plant, name):
    bay = BAYS[name]
    values = {tag: plant.breakers[tag].position for tag in bay.tags}
    values.update(bay.inputs(plant))
    # Hand reset of bay lockouts: a counter that changes on each operator reset.
    values.update(reset_load=plant.zone_resets["load_bus"], reset_micro=plant.zone_resets["micro_bus"])
    return "IN " + " ".join(f"{k}={v}" for k, v in values.items())


class FieldServer:
    def __init__(self, plant, lock, host="127.0.0.1", port=0):
        self.plant, self.lock = plant, lock
        self.paused = set()      # IEDs whose field wiring is cut, for tests
        self.connected = set()
        self.running = True
        self.listener = socket.create_server((host, port))
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def close(self):
        self.running = False
        self.listener.close()

    def _accept(self):
        while self.running:
            try:
                connection, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection):
        name, buffer, due = None, b"", 0.0
        connection.settimeout(0.02)
        try:
            with connection:
                while self.running:
                    try:
                        data = connection.recv(1024)
                        if not data:
                            return
                        buffer += data
                    except TimeoutError:
                        pass
                    if len(buffer) > 4096:
                        return
                    while b"\n" in buffer:
                        raw, buffer = buffer.split(b"\n", 1)
                        parts = raw.decode("ascii", "replace").split()
                        if len(parts) == 2 and parts[0] == "HELLO" and parts[1] in BAYS:
                            name = parts[1]
                            self.connected.add(name)
                        elif name and len(parts) == 2 and parts[0] == "TRIP" and parts[1] in BAYS[name].tags:
                            with self.lock:
                                if name not in self.paused:
                                    self.plant.trip(parts[1], f"bus protection, by {name}")
                        elif name == "BUSPROT" and len(parts) == 2 and parts[0] == "ZONE" \
                                and parts[1] in ("load_bus", "micro_bus"):
                            with self.lock:
                                if name not in self.paused:
                                    self.plant.zone_operated(parts[1])
                        elif name and len(parts) == 3 and parts[0] == "OPERATE" and parts[1] in BAYS[name].tags:
                            with self.lock:
                                ok = name not in self.paused and self.plant.field_operate(parts[1], parts[2] == "1")
                            if not ok:
                                connection.sendall(f"REJECT {parts[1]}\n".encode())
                    if name and time.monotonic() >= due:
                        due = time.monotonic() + PERIOD
                        if name not in self.paused:
                            with self.lock:
                                line = input_line(self.plant, name)
                            connection.sendall((line + "\n").encode())
        except OSError:
            pass
        finally:
            self.connected.discard(name)
