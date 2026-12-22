import base64
import unittest
import xml.etree.ElementTree as ET

from frontends.gamespy.protocols.web_services.modules.auth.contracts.ps3_ticket import (
    MAX_TICKET_BYTES,
    parse_np_ticket,
)

NS = "http://gamespy.net/AuthService/"


def operation(body: str) -> ET.Element:
    return ET.fromstring(f'<LoginPs3Cert xmlns="{NS}">{body}</LoginPs3Cert>')


class PS3TicketTransportTests(unittest.TestCase):
    def test_nested_base64(self):
        self.assertEqual(
            parse_np_ticket(operation("<npticket><Value>dGVzdA==</Value></npticket>"), NS),
            "dGVzdA==",
        )

    def test_line_wrapped_base64(self):
        self.assertEqual(
            parse_np_ticket(operation("<npticket><Value> dGVz\n dA== </Value></npticket>"), NS),
            "dGVzdA==",
        )

    def test_invalid_forms(self):
        for body in (
            "",
            "<npticket>dGVzdA==</npticket>",
            "<npticket><Value/></npticket>",
            "<npticket><Value>!!!</Value></npticket>",
            "<npticket><Value>dGVzdA==</Value><Value>dGVzdA==</Value></npticket>",
            "<npticket><Value>dGVzdA==</Value></npticket>" * 2,
            "<npticket><Value>dGVzdA==<extra/></Value></npticket>",
            "<npticket>unexpected<Value>dGVzdA==</Value></npticket>",
            "<npticket><Value>dGVzdA==</Value>unexpected</npticket>",
            "<npticket><Value>dGVzdA=</Value></npticket>",
            "<npticket><Value>YR==</Value></npticket>",
        ):
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    parse_np_ticket(operation(body), NS)

    def test_size_limit(self):
        oversized = base64.b64encode(b"x" * (MAX_TICKET_BYTES + 1)).decode()
        with self.assertRaises(ValueError):
            parse_np_ticket(operation(f"<npticket><Value>{oversized}</Value></npticket>"), NS)


if __name__ == "__main__":
    unittest.main()
