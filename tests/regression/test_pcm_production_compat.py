"""Isolated PCM regressions; no service configuration or live credentials needed."""
import ast
import hashlib
from enum import Enum, IntEnum, IntFlag
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest import TestCase, main
from unittest.mock import MagicMock

PCM = Path("src/frontends/gamespy/protocols/presence_connection_manager")


def load_node(path, name, namespace, class_name=None):
    body = ast.parse(path.read_text()).body
    if class_name:
        body = next(node.body for node in body
                    if isinstance(node, ast.ClassDef) and node.name == class_name)
    node = next(node for node in body if getattr(node, "name", None) == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"),
         namespace)
    return namespace[name]


def load_enum(name):
    return load_node(PCM / "aggregates/enums.py", name,
                     dict(Enum=Enum, IntEnum=IntEnum, IntFlag=IntFlag))


class PCMCompatibilityTests(TestCase):
    def test_server_proof_spacing_challenge_order_and_partner_prefix(self):
        login_type = load_enum("LoginType")
        partner = load_enum("GPPartnerId")
        proof = load_node(PCM / "aggregates/login_challenge.py",
                          "LoginChallengeProof",
                          dict(hashlib=hashlib, LoginType=login_type, GPPartnerId=partner))
        verifier = "a" * 32
        user = "driver@example.invalid"
        client, server = "x" * 14, "0123456789"
        for kind, partner_id, expected_user in (
            (login_type.NICK_EMAIL, partner.GAMESPY.value, user),
            (login_type.NICK_EMAIL, partner.GAMESPY.value + 1,
             f"{partner.GAMESPY.value + 1}@{user}"),
            (login_type.AUTH_TOKEN, partner.GAMESPY.value + 1, user),
        ):
            with self.subTest(kind=kind, partner=partner_id):
                expected = hashlib.md5(
                    (verifier + " " * 48 + expected_user +
                     server + client + verifier).encode()
                ).hexdigest()
                self.assertEqual(
                    proof(user, kind, partner_id, client, server, verifier).generate_proof(),
                    expected,
                )

    def test_quiet_flags_default_when_unspecified(self):
        quiet = load_enum("QuietModeType")
        parse_other = load_node(PCM / "contracts/requests.py", "parse_other_data",
                                {"QuietModeType": quiet}, "LoginRequest")
        req = SimpleNamespace(_request_dict={"gamename": "mclub3ps2"})
        parse_other(req)
        self.assertEqual(req.quiet_mode_flags, quiet.SILENCE_NONE)

    def test_explicit_quiet_flags_are_preserved(self):
        quiet = load_enum("QuietModeType")
        parse_other = load_node(PCM / "contracts/requests.py", "parse_other_data",
                                {"QuietModeType": quiet}, "LoginRequest")
        req = SimpleNamespace(_request_dict={"quiet": str(int(quiet.SILENCE_MESSAGE))})
        parse_other(req)
        self.assertEqual(req.quiet_mode_flags, quiet.SILENCE_MESSAGE)

    def test_unsupported_invite_does_not_prevent_following_keepalive(self):
        request_type = load_enum("RequestType")
        client = MagicMock()
        handler, request = MagicMock(), MagicMock()
        ns = dict(RequestType=request_type, CmdHandlerBase=object,
                  TYPE_CHECKING=TYPE_CHECKING, KeepAliveHandler=handler,
                  KeepAliveRequest=request)
        parse = load_node(PCM / "applications/switcher.py",
                          "_process_raw_request", ns, "Switcher")
        dispatch = load_node(PCM / "applications/switcher.py",
                             "_create_cmd_handlers", ns, "Switcher")
        invite = r"\inviteto\\sesskey\1111\productid\1025\profileid\2\final" + "\\"
        keepalive = r"\ka\\final" + "\\"
        instance = SimpleNamespace(_raw_request=invite + keepalive, _client=client,
                                   _requests=[])
        parse(instance)
        self.assertEqual([name for name, _ in instance._requests],
                         [request_type.INVITETO, request_type.KA])
        self.assertIsNone(dispatch(instance, *instance._requests[0]))
        self.assertIs(dispatch(instance, *instance._requests[1]), handler.return_value)
        request.assert_called_once_with(keepalive)
        handler.assert_called_once_with(client, request.return_value)


if __name__ == "__main__":
    main()
