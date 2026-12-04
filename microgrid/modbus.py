"""Modbus TCP equipment interface for the inverter-based BESS, DER (PV) and GENSET.

Illustrative, SunSpec-inspired holding-register layout -- not a full SunSpec model,
and not validated against an independent Modbus client (unlike the IEC 61850 side; see
microgrid/README.md). Needs the third-party `pymodbus` package (BSD-3-Clause), not
part of the lab's otherwise standard-library HTTP server.

One TCP server, one port (default 502), all three devices on it as separate unit
("device") IDs -- the conventional Modbus TCP arrangement, not one port per device.
Read from and written to the live plant model directly: there is no separate
"equipment" process to connect to, matching how the plant already models this
equipment. The server runs in its own asyncio event loop, in one background thread
of the main lab process.

    Unit ID 1  BESS    2  DER (PV)    3  GENSET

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
DEFAULT_PORT = 502
UNIT_IDS = {"BESS": 1, "DER": 2, "GENSET": 3}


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
    """One Modbus TCP server, one device (unit ID) per name added, served from one
    asyncio event loop in a background thread. Read and write callbacks run on that
    thread; they must not block it, so they only ever take `lock` briefly.

    Usage: add() every device, then serve() once to actually open the port.
    """

    def __init__(self, plant, lock):
        (self._DeviceContext, self._ServerContext, self._LiveBlock, self._ExcCodes,
         self._TcpServer) = _import_pymodbus()
        self._plant, self._lock = plant, lock
        self._devices = {}   # unit id -> ModbusDeviceContext
        self._server = None
        self.address = None
        self.units = dict(UNIT_IDS)   # for status display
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

    def add(self, name):
        """Register one device by name (see UNIT_IDS). Call serve() afterwards to
        actually start listening; add() alone does not open any port."""
        if self._server is not None:
            raise RuntimeError("add() must be called before serve()")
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

        block = self._LiveBlock(get_values, set_values)
        self._devices[UNIT_IDS[name]] = self._DeviceContext(hr=block)

    def serve(self, host, port=DEFAULT_PORT):
        """Open the single listener for every device added so far. Raises OSError if
        the port cannot be bound."""
        context = self._ServerContext(devices=self._devices, single=False)

        async def start():
            # ModbusTcpServer needs a running loop to construct, so build and start
            # it in the same coroutine, scheduled onto the hub's own loop thread.
            server = self._TcpServer(context, address=(host, port))
            await server.serve_forever(background=True)
            return server

        self._server = asyncio.run_coroutine_threadsafe(start(), self._loop).result(5)
        self.address = f"{host}:{port}"

    def close(self):
        if not self._loop:
            return
        if self._server is not None:
            try:
                asyncio.run_coroutine_threadsafe(self._server.shutdown(), self._loop).result(5)
            except Exception:
                pass
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(5)
        self._loop.close()
        self._loop, self._server, self._devices, self.address = None, None, {}, None
