"""Modbus TCP equipment interface for the inverter-based BESS, DER (PV) and GENSET.

Illustrative, SunSpec-inspired holding-register layout -- not a full SunSpec model,
and not validated against an independent Modbus client (unlike the IEC 61850 side; see
microgrid/README.md). Needs the third-party `pymodbus` package (BSD-3-Clause), not
part of the lab's otherwise standard-library HTTP server.

Each device is a separate Modbus TCP server, read from and written to the live plant
model directly (there is no separate "equipment" process to connect to, matching how
the plant already models this equipment). All three run in one asyncio event loop, in
one background thread of the main lab process.

Holding registers, 16-bit, PDU addresses 0-based as given here. Power values are
two's-complement signed; everything else is unsigned.

    0  ready            0 or 1                                            read only
    1  connected        0 (breaker open) or 1 (closed)                    read only
    2  power_kw_x10     signed, output kW * 10 (BESS: + discharge, - charge)  read only
    3  limit_pct_x10    0..1000 (0.0-100.0 %)                             read/write, default 1000
    4  alarm            0 or 1                                            read only
    5  BESS: soc_pct_x10 (0..1000)      DER: inverter_mode (0 off, 1 running, 2 fault)
       GENSET: fuel_pct_x10 (0..1000)
    6  BESS: reserve_mode (0/1)         DER: unused (0)
       GENSET: engine_state (0 stopped, 1 starting, 2 running, 3 failed, 4 cooldown)

Register 3 is the only writable point. A write takes effect on the plant's next
dispatch step and is logged as a scenario event, same as any other instructor input.
"""
import asyncio
import threading

from . import ratings as R

REGISTER_COUNT = 7
LIMIT_REGISTER = 3
ENGINE_STATES = ("stopped", "starting", "running", "failed", "cooldown")
DEFAULT_PORTS = {"BESS": 502, "DER": 503, "GENSET": 504}


def _u16(value):
    return max(0, min(65535, int(round(value))))


def _signed(value):
    return _u16(value) if value >= 0 else _u16(65536 + value)


def read_bess(plant):
    return [int(plant.available["bess"]), int(plant.is_closed("Q2D")), _signed(plant.power["bess"] * 10),
            _u16(plant.limits["BESS"] * 1000), int(not plant.available["bess"]),
            _u16(plant.soc * 10), int(plant.reserve_only())]


def read_der(plant):
    running = plant.pv_connected()
    mode = 2 if not plant.available["pv"] else 1 if running else 0
    return [int(plant.available["pv"]), int(plant.is_closed("Q2A")), _signed(plant.power["pv"] * 10),
            _u16(plant.limits["DER"] * 1000), int(not plant.available["pv"]), mode, 0]


def read_genset(plant):
    return [int(plant.dg_state != "failed"), int(plant.is_closed("Q2E")), _signed(plant.power["dg"] * 10),
            _u16(plant.limits["GENSET"] * 1000), int(plant.dg_state == "failed"),
            _u16(plant.fuel / R.DG_FUEL_L * 1000), ENGINE_STATES.index(plant.dg_state)]


READERS = {"BESS": read_bess, "DER": read_der, "GENSET": read_genset}


def _import_pymodbus():
    try:
        from pymodbus.datastore import ModbusDeviceContext, ModbusServerContext
        from pymodbus.datastore.store import BaseModbusDataBlock, ExcCodes
        from pymodbus.server import ModbusTcpServer
    except ImportError as error:
        raise ImportError("Modbus needs the pymodbus package: pip install pymodbus") from error

    class LiveBlock(BaseModbusDataBlock):
        """A holding-register block backed by get/set callbacks instead of a fixed
        array, so every read reflects the plant's current state."""

        def __init__(self, get_fn, set_fn):
            self.address = 0
            self.default_value = 0
            self.values = [0] * REGISTER_COUNT
            self._get, self._set = get_fn, set_fn

        def getValues(self, address, count=1):
            return self._get(address, count)

        def setValues(self, address, values):
            return self._set(address, values)

        def reset(self):
            pass

    return ModbusDeviceContext, ModbusServerContext, LiveBlock, ExcCodes, ModbusTcpServer


class Hub:
    """One asyncio event loop, in one background thread, hosting one Modbus TCP
    server per device added. Read and write callbacks run on that thread; they must
    not block it, so they only ever take `lock` briefly.
    """

    def __init__(self, plant, lock):
        (self._DeviceContext, self._ServerContext, self._LiveBlock, self._ExcCodes,
         self._TcpServer) = _import_pymodbus()
        self._plant, self._lock = plant, lock
        self._servers = {}
        self.ports = {}       # name -> "host:port", for status display
        self._loop = None
        ready = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(ready,), daemon=True)
        self._thread.start()
        if not ready.wait(5):
            raise OSError("Modbus event loop did not start")

    def _run(self, ready):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        ready.set()
        self._loop.run_forever()

    def add(self, name, host, port=None):
        """Start one device's server. Raises OSError if the port cannot be bound."""
        port = DEFAULT_PORTS[name] if port is None else port
        read = READERS[name]

        def get_values(address, count=1):
            index = address - 1   # pymodbus's own convention: PDU address 0 arrives as 1
            if index < 0 or index + count > REGISTER_COUNT:
                return self._ExcCodes.ILLEGAL_ADDRESS
            with self._lock:
                return read(self._plant)[index:index + count]

        def set_values(address, values):
            index = address - 1
            if index != LIMIT_REGISTER or len(values) != 1:
                return self._ExcCodes.ILLEGAL_FUNCTION
            value = values[0]
            if not 0 <= value <= 1000:
                return self._ExcCodes.ILLEGAL_VALUE
            with self._lock:
                self._plant.set_power_limit(name, value / 1000.0)
            return None

        async def start():
            # ModbusTcpServer needs a running loop to construct, so build and start
            # it in the same coroutine, scheduled onto the hub's own loop thread.
            block = self._LiveBlock(get_values, set_values)
            context = self._ServerContext(devices=self._DeviceContext(hr=block), single=True)
            server = self._TcpServer(context, address=(host, port))
            await server.serve_forever(background=True)
            return server

        self._servers[name] = asyncio.run_coroutine_threadsafe(start(), self._loop).result(5)
        self.ports[name] = f"{host}:{port}"

    def close(self):
        if not self._loop:
            return

        async def shutdown():
            for server in self._servers.values():
                await server.shutdown()

        try:
            asyncio.run_coroutine_threadsafe(shutdown(), self._loop).result(5)
        except Exception:
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(5)
        self._loop.close()
        self._loop, self._servers = None, {}
