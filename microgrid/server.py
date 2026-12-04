"""HTTP API, server-sent events and the HMI page. Standard library only.

    python -m microgrid.server [--port 8095] [--lineup normal] [--speed 1]
    python -m microgrid.server --ieds bench
    python -m microgrid.server --modbus       (BESS/DER/GENSET on Modbus TCP, one port, needs pymodbus)
    sh microgrid/ied/netlab.sh serve          (Linux: virtual station network, real GOOSE)

Binds to loopback. There is no authentication: operator and scenario requests
share one endpoint, so do not expose it to participants or a shared network.
"""
import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import ratings as R
from .lab import Lab, TICK

PAGE = Path(__file__).with_name("web") / "index.html"
LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]")


class Service:
    def __init__(self, lineup, speed):
        self.lab = Lab(lineup)
        self.lock = threading.Lock()
        self.speed = speed
        self.running = True
        self.station = None
        self.modbus = None

    def attach_ieds(self, **options):
        """Hand TRANSFORMER and MICRO_IN bays to real IED processes (real time only)."""
        from .station import Station
        self.speed = 1.0
        self.station = Station(self.lab.plant, self.lock, **options)

    def attach_modbus(self, host="127.0.0.1", port=None):
        """Serve BESS, DER and GENSET as Modbus TCP equipment on one port (default
        502), as separate unit IDs (see modbus.UNIT_IDS), independent of the IEC
        61850 IEDs (see microgrid/modbus.py). Needs the pymodbus package."""
        from . import modbus
        self.speed = 1.0
        self.modbus = modbus.Hub(self.lab.plant, self.lock)
        for name in modbus.UNIT_IDS:
            self.modbus.add(name)
        self.modbus.serve(host, modbus.DEFAULT_PORT if port is None else port)

    def close(self):
        self.running = False
        if self.station:
            self.station.close()
            self.station = None
        if self.modbus:
            self.modbus.close()
            self.modbus = None

    def clock(self):
        """Advance simulation time against the monotonic clock in fixed ticks."""
        previous, owed = time.monotonic(), 0.0
        while self.running:
            time.sleep(TICK)
            now = time.monotonic()
            owed = min(owed + (now - previous) * self.speed, 600.0)
            previous = now
            with self.lock:
                while owed >= TICK:
                    self.lab.plant.step(TICK)
                    self.lab.supervisor.step(TICK)
                    owed -= TICK

    def snapshot(self):
        with self.lock:
            return {**self.lab.snapshot(), "speed": self.speed,
                    "station": self.station.snapshot() if self.station else None,
                    "modbus": {"address": self.modbus.address, "units": self.modbus.units}
                    if self.modbus else None}

    def request(self, data):
        with self.lock:
            if data.get("type") == "speed":
                value = float(data.get("value"))
                if not 1 <= value <= 600:
                    raise ValueError("speed must be between 1 and 600")
                if self.station and value != 1:
                    return False, "IEDs run in real time: speed stays at 1x"
                self.speed = value
                return True, ""
            return self.lab.request(data)


def make_handler(service):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def local_request(self):
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            return host in LOCAL_HOSTS

        def reply(self, status, body, content_type="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.local_request():
                return self.reply(403, {"error": "Loopback host required"})
            if self.path == "/":
                return self.reply(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if self.path == "/api/state":
                return self.reply(200, service.snapshot())
            if self.path == "/api/events":
                return self.stream()
            self.reply(404, {"error": "Not found"})

        def stream(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                while service.running:
                    self.wfile.write(f"data: {json.dumps(service.snapshot())}\n\n".encode())
                    self.wfile.flush()
                    time.sleep(0.25)
            except OSError:
                pass

        def do_POST(self):
            # A JSON content type cannot be sent cross-origin without a preflight,
            # which this server never grants.
            if not self.local_request():
                return self.reply(403, {"error": "Loopback host required"})
            if self.path != "/api/request":
                return self.reply(404, {"error": "Not found"})
            if (self.headers.get("Content-Type") or "").split(";")[0] != "application/json":
                return self.reply(415, {"error": "application/json required"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length <= 4096:
                    raise ValueError("Body length out of range")
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError("Object required")
                accepted, message = service.request(data)
            except (ValueError, TypeError, KeyError) as error:
                return self.reply(400, {"error": str(error)})
            self.reply(200 if accepted else 409, {"accepted": accepted, "message": message})

    return Handler


def main(argv=None):
    parser = argparse.ArgumentParser(description="Virtual microgrid lab, Increment 1")
    parser.add_argument("--port", type=int, default=8095)
    parser.add_argument("--lineup", choices=sorted(R.LINEUPS), default="normal")
    parser.add_argument("--speed", type=float, default=1.0, help="simulated seconds per second")
    parser.add_argument("--ieds", choices=("none", "bench", "netns"), default="none",
                        help="run the bay IEDs; 'bench' peer link is not GOOSE, 'netns' needs netlab")
    parser.add_argument("--iec104", action="store_true",
                        help="also run the IEC 104 gateway and control centre (needs --ieds)")
    parser.add_argument("--iec104-policy", choices=("visibility", "accept", "disabled"), default="visibility",
                        help="remote command policy: refuse-and-record (default), forward, or no listener at all")
    parser.add_argument("--modbus", action="store_true",
                        help="serve BESS, DER and GENSET as Modbus TCP equipment (needs pymodbus); "
                             "independent of --ieds")
    parser.add_argument("--modbus-host", default="127.0.0.1", help="bind address for the Modbus server")
    parser.add_argument("--modbus-port", type=int, default=None, help="default 502; needs privilege on Linux")
    args = parser.parse_args(argv)
    service = Service(args.lineup, args.speed)
    if args.ieds != "none":
        wiring = None
        if args.ieds == "netns":
            from .netlab import Netns
            wiring = Netns()
        try:
            service.attach_ieds(wiring=wiring, iec104=args.iec104, iec104_policy=args.iec104_policy)
        except OSError as error:
            parser.error(str(error))
    if args.modbus:
        try:
            service.attach_modbus(host=args.modbus_host, port=args.modbus_port)
        except (ImportError, OSError) as error:
            parser.error(str(error))
    threading.Thread(target=service.clock, daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(service))
    server.daemon_threads = True
    print(f"Microgrid lab at http://127.0.0.1:{args.port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        service.close()
        server.server_close()


if __name__ == "__main__":
    main()
