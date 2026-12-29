"""Exercise actual FastAPI routing without a live database or message broker."""
import json
from pathlib import Path
from unittest.mock import patch

import pytest
import requests
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def backend(tmp_path_factory):
    # The backend opens a database connection on import. Use synthetic local
    # configuration and mock only external I/O, not routing or validation.
    directory = tmp_path_factory.mktemp("backend-http")
    (directory / "log").mkdir()
    config = json.loads(Path("common/config.json").read_text())
    config["logging"]["path"] = str(directory / "log")
    config["backend"]["is_check_public_ip"] = False
    config_file = directory / "config.json"
    config_file.write_text(json.dumps(config))
    with patch.dict("os.environ", {"UNISPY_CONFIG": str(config_file)}), \
         patch("sqlalchemy.create_engine"):
        from backends.routers.home import app
        from backends.protocols.gamespy.chat import brocker as chat
        from backends.protocols.gamespy.query_report import broker as qr
        from frontends.gamespy.library.abstractions.server_launcher import ServiceBase

        with patch.object(chat.BROCKER, "subscribe") as chat_sub, \
             patch.object(qr.BROCKER, "subscribe") as qr_sub:
            with TestClient(app) as client:
                chat_sub.assert_called_once()
                qr_sub.assert_called_once()
                yield client, ServiceBase


def test_frontend_heartbeat_uses_json_content_type(backend):
    client, service = backend
    config = {
        "server_id": "12345678-1234-4234-8234-123456789abc",
        "server_name": "Chat",
        "listening_address": "127.0.0.1",
        "listening_port": 6667,
    }

    def post(url, data, headers, timeout):
        # Prepare the same body and headers that Requests would send on the wire.
        prepared = requests.Request("POST", url, data=data, headers=headers).prepare()
        return client.post("/", content=prepared.body, headers=prepared.headers)

    with patch.object(requests, "post", side_effect=post):
        assert service.get_data_from_backends("http://testserver/", json.dumps(config)) == {
            "status": "online"
        }

    # Do not disable the upgraded framework's strict Content-Type protection.
    assert client.post("/", content=json.dumps(config)).status_code == 400


def test_regression_routes_and_validation_response(backend):
    client, _ = backend
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    paths = schema.json()["paths"]
    for route in (
        "/GameSpy/PresenceConnectionManager/LoginHandler",
        "/GameSpy/WebServices/LoginProfileHandler",
        "/GameSpy/GameStatus/AuthGameHandler",
        "/GameSpy/ServerBrowserV2/ServerMainListHandler",
        "/GameSpy/NatNegotiation/InitHandler",
    ):
        assert "post" in paths[route]
        response = client.post(route, json={})
        assert response.status_code == 400
        assert response.json()["exception_name"] == "RequestValidationError"


@pytest.mark.parametrize("route", ["/GameSpy/Chat/ws", "/GameSpy/QueryReport/ws"])
def test_websocket_handshake(backend, route):
    client, _ = backend
    with client.websocket_connect(route) as ws:
        ws.send_json({"test": True})
