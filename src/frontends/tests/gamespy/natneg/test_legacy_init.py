import unittest

from frontends.gamespy.protocols.natneg.contracts.requests import InitRequest
from frontends.gamespy.protocols.natneg.contracts.responses import InitResponse
from frontends.gamespy.protocols.natneg.contracts.results import InitResult


class LegacyInitTests(unittest.TestCase):
    def test_short_v1_init(self):
        for port_type in (0, 1, 2):
            with self.subTest(port_type=port_type):
                packet = bytes.fromhex("fd fc 1e 66 6a b2 01 00 e0 9e 78 b7") + bytes((port_type, 1, 1))
                request = InitRequest(packet)
                request.parse()
                self.assertEqual(request.version, 1)
                self.assertEqual(request.cookie, 0xe09e78b7)
                self.assertEqual(request.private_ip, "0.0.0.0")
                self.assertEqual(request.private_port, 0)
                result = InitResult(
                    public_ip_addr="192.0.2.1", public_port=3658,
                    version=request.version, cookie=request.cookie,
                    port_type=request.port_type, client_index=request.client_index,
                    use_game_port=request.use_game_port,
                )
                response = InitResponse(result)
                response.build()
                self.assertEqual(response.sending_buffer, packet[:7] + b"\x01" + packet[8:])

    def test_extended_v2_init(self):
        packet = bytes.fromhex("fd fc 1e 66 6a b2 02 00 e0 9e 78 b7 00 00 01 c0 a8 01 02 0e 4a")
        request = InitRequest(packet)
        request.parse()
        self.assertEqual(request.private_ip, "192.168.1.2")
        self.assertEqual(request.private_port, 3658)

    def test_short_v2_rejected(self):
        request = InitRequest(bytes.fromhex("fd fc 1e 66 6a b2 02 00 e0 9e 78 b7 00 01 01"))
        with self.assertRaises(ValueError):
            request.parse()
