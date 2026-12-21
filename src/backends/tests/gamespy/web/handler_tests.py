import unittest

from backends.protocols.gamespy.web_services.handlers import LoginRemoteAuthHandler
from backends.protocols.gamespy.web_services.requests import LoginRemoteAuthRequest
from frontends.gamespy.protocols.web_services.modules.auth.exceptions.general import AuthException


class HandlerTests(unittest.TestCase):
    def test_sdk_login_remote_auth(self):
        with self.assertRaises(AuthException) as context:
            raw = {"raw_request": "<?xml version=\"1.0\" encoding=\"UTF-8\"?><SOAP-ENV:Envelope xmlns:SOAP-ENV=\"http://schemas.xmlsoap.org/soap/envelope/\" xmlns:SOAP-ENC=\"http://schemas.xmlsoap.org/soap/encoding/\" xmlns:xsi=\"http://www.w3.org/2001/XMLSchema-instance\" xmlns:xsd=\"http://www.w3.org/2001/XMLSchema\" xmlns:ns1=\"http://gamespy.net/AuthService/\"><SOAP-ENV:Body><ns1:LoginRemoteAuthWithGameId><ns1:version>1</ns1:version><ns1:gameid>0</ns1:gameid><ns1:partnercode>0</ns1:partnercode><ns1:namespaceid>0</ns1:namespaceid><ns1:authtoken>invalid-test-token</ns1:authtoken><ns1:challenge>test0001</ns1:challenge></ns1:LoginRemoteAuthWithGameId></SOAP-ENV:Body></SOAP-ENV:Envelope>",
                   "version": 1, "partner_code": 0, "namespace_id": 0, "auth_token": "invalid-test-token", "challenge": "test0001", "game_id": 0, "client_ip": "192.0.2.1", "server_id": "00000000-0000-4000-8000-000000000001", "client_port": 57502}
            request = LoginRemoteAuthRequest.model_validate(raw)
            handler = LoginRemoteAuthHandler(request)
            handler.handle()
            handler.response

    def test_sdk_login_remote_auth_fake_data(self):
        raw = {"raw_request": "",
               "version": 1, "partner_code": 0, "namespace_id": 0, "auth_token": "example_auth", "challenge": "LH8c.DLe", "game_id": 0, "client_ip": "192.0.2.1", "server_id": "00000000-0000-4000-8000-000000000001", "client_port": 57502}
        request = LoginRemoteAuthRequest.model_validate(raw)
        handler = LoginRemoteAuthHandler(request)
        handler.handle()
        handler.response

    def test_sdk_login_uniquenick(self):
        raw = {}
