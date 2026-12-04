"""Modbus TCP wire protocol: register values, read/write, bounds, unit-ID routing. See
test_acceptance.py's PowerLimits for the plant-side effect of the setpoint, which needs
no pymodbus.

Skipped unless pymodbus is installed (pip install pymodbus; BSD-3-Clause, not part of
the lab's otherwise standard-library dependencies).
"""
import importlib.util
import socket
import threading
import unittest

from microgrid import ratings as R
from microgrid.lab import Lab

HAVE_PYMODBUS = importlib.util.find_spec("pymodbus") is not None


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(HAVE_PYMODBUS, "pip install pymodbus")
class ModbusEquipment(unittest.TestCase):
    def setUp(self):
        from pymodbus.client import ModbusTcpClient
        from microgrid import modbus
        self.lab = Lab(auto=False)
        self.hub = modbus.Hub(self.lab.plant, threading.Lock())
        for name in modbus.UNIT_IDS:
            self.hub.add(name)
        self.port = free_port()
        self.hub.serve("127.0.0.1", self.port)
        self.addCleanup(self.hub.close)
        self.client = ModbusTcpClient("127.0.0.1", port=self.port)
        self.assertTrue(self.client.connect())
        self.addCleanup(self.client.close)
        self.units = modbus.UNIT_IDS

    def read(self, name, address=0, count=7):
        result = self.client.read_holding_registers(address, count=count, device_id=self.units[name])
        self.assertFalse(result.isError(), result)
        return result.registers

    def write(self, name, address, value):
        return self.client.write_register(address, value, device_id=self.units[name])

    def test_one_server_three_units_on_one_port(self):
        self.assertEqual(self.hub.address, f"127.0.0.1:{self.port}")
        self.assertEqual(self.units, {"BESS": 1, "DER": 2, "GENSET": 3})

    def test_genset_telemetry_matches_the_plant(self):
        registers = self.read("GENSET")
        self.assertEqual(registers[0], int(self.lab.plant.dg_state != "failed"))       # ready
        self.assertEqual(registers[1], int(self.lab.plant.is_closed("Q2E")))           # connected
        self.assertEqual(registers[3], 1000)                                            # limit 100.0 %
        self.assertEqual(registers[6], 0)                                               # engine_state stopped
        self.lab.plant.dg_start()
        self.lab.run(R.DG_START_S + 1)
        registers = self.read("GENSET")
        self.assertEqual(registers[6], 2)                                               # running
        self.assertGreater(registers[5], 0)                                             # fuel > 0 %

    def test_bess_telemetry_matches_the_plant(self):
        registers = self.read("BESS")
        self.assertEqual(registers[1], int(self.lab.plant.is_closed("Q2D")))
        self.assertEqual(registers[5], round(self.lab.plant.soc * 10))

    def test_der_telemetry_matches_the_plant(self):
        registers = self.read("DER")
        self.assertEqual(registers[1], int(self.lab.plant.is_closed("Q2A")))
        self.assertEqual(registers[6], 0)                                               # unused register

    def test_power_limit_write_reaches_the_plant(self):
        write = self.write("GENSET", 3, 500)
        self.assertFalse(write.isError(), write)
        self.assertEqual(self.lab.plant.limits["GENSET"], 0.5)
        self.assertEqual(self.read("GENSET", 3, 1), [500])

    def test_a_write_to_one_unit_does_not_touch_another(self):
        self.write("BESS", 3, 250)
        self.assertEqual(self.lab.plant.limits["BESS"], 0.25)
        self.assertEqual(self.lab.plant.limits["DER"], 1.0)
        self.assertEqual(self.lab.plant.limits["GENSET"], 1.0)
        self.assertEqual(self.read("DER", 3, 1), [1000])

    def test_out_of_range_write_is_refused(self):
        write = self.write("BESS", 3, 5000)
        self.assertTrue(write.isError())
        self.assertEqual(self.lab.plant.limits["BESS"], 1.0)

    def test_read_only_register_cannot_be_written(self):
        write = self.write("DER", 0, 1)
        self.assertTrue(write.isError())

    def test_out_of_bounds_address_is_refused(self):
        result = self.client.read_holding_registers(100, count=1, device_id=self.units["BESS"])
        self.assertTrue(result.isError())

    def test_unknown_unit_id_is_refused(self):
        result = self.client.read_holding_registers(0, count=1, device_id=9)
        self.assertTrue(result.isError())


if __name__ == "__main__":
    unittest.main()
