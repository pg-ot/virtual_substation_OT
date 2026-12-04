"""Modbus TCP wire protocol: register values, read/write, bounds. See test_acceptance.py's
PowerLimits for the plant-side effect of the setpoint, which needs no pymodbus.

Skipped unless pymodbus is installed (pip install pymodbus; BSD-3-Clause, not part of
the lab's otherwise standard-library dependencies).
"""
import importlib.util
import threading
import unittest

from microgrid import ratings as R
from microgrid.lab import Lab

HAVE_PYMODBUS = importlib.util.find_spec("pymodbus") is not None


@unittest.skipUnless(HAVE_PYMODBUS, "pip install pymodbus")
class ModbusEquipment(unittest.TestCase):
    def setUp(self):
        from pymodbus.client import ModbusTcpClient
        from microgrid import modbus
        self.lab = Lab(auto=False)
        self.hub = modbus.Hub(self.lab.plant, threading.Lock())
        self.ports = {}
        for name in modbus.DEFAULT_PORTS:
            port = self._free_port()
            self.hub.add(name, "127.0.0.1", port)
            self.ports[name] = port
        self.addCleanup(self.hub.close)
        self.clients = {name: ModbusTcpClient("127.0.0.1", port=port) for name, port in self.ports.items()}
        for client in self.clients.values():
            self.assertTrue(client.connect())
            self.addCleanup(client.close)

    @staticmethod
    def _free_port():
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def read(self, name, address=0, count=7):
        result = self.clients[name].read_holding_registers(address, count=count)
        self.assertFalse(result.isError(), result)
        return result.registers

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
        write = self.clients["GENSET"].write_register(3, 500)
        self.assertFalse(write.isError(), write)
        self.assertEqual(self.lab.plant.limits["GENSET"], 0.5)
        self.assertEqual(self.read("GENSET", 3, 1), [500])

    def test_out_of_range_write_is_refused(self):
        write = self.clients["BESS"].write_register(3, 5000)
        self.assertTrue(write.isError())
        self.assertEqual(self.lab.plant.limits["BESS"], 1.0)

    def test_read_only_register_cannot_be_written(self):
        write = self.clients["DER"].write_register(0, 1)
        self.assertTrue(write.isError())

    def test_out_of_bounds_address_is_refused(self):
        result = self.clients["BESS"].read_holding_registers(100, count=1)
        self.assertTrue(result.isError())

    def test_all_three_servers_run_independently(self):
        for name in self.ports:
            registers = self.read(name)
            self.assertEqual(len(registers), 7)


if __name__ == "__main__":
    unittest.main()
