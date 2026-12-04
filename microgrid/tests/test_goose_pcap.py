import unittest
from pathlib import Path

from microgrid import goose_pcap

CAPTURE = Path(__file__).resolve().parents[2] / "training" / "captures" / "goose-legitimate-trip.pcap"


class Decoder(unittest.TestCase):
    @unittest.skipUnless(CAPTURE.exists(), "repository capture not present")
    def test_decodes_the_repository_feeder_capture(self):
        messages = list(goose_pcap.read(CAPTURE))
        self.assertTrue(messages)
        first = messages[0]
        self.assertEqual(first["gocb"], "PRF01LD0/LLN0$GO$Protection")
        self.assertEqual(first["appid"], 0x1000)
        self.assertEqual(len(first["values"]), 2)
        self.assertEqual({m["values"][0] for m in messages}, {True, False})


if __name__ == "__main__":
    unittest.main()
