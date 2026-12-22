"""Exercise HTTP and WebSocket behavior through the locked framework packages."""
from uuid import uuid4

from fastapi import APIRouter, FastAPI, WebSocket
from fastapi.testclient import TestClient

from backends.library.abstractions.contracts import OKResponse, RequestBase


def test_json_and_websocket_contract():
    # Use the real UniSpy request and response models, without live DB or Redis.
    router = APIRouter()

    @router.post("/contract", response_model=OKResponse)
    def contract(request: RequestBase):
        assert request.client_port == 12345
        return OKResponse()

    @router.websocket("/ws")
    async def websocket_contract(socket: WebSocket):
        await socket.accept()
        await socket.send_text(await socket.receive_text())

    app = FastAPI()
    app.include_router(router)
    payload = {
        "server_id": str(uuid4()),
        "raw_request": "test",
        "client_ip": "127.0.0.1",
        "client_port": 12345,
    }
    with TestClient(app) as client:
        response = client.post("/contract", json=payload)
        assert response.status_code == 200
        assert response.json() == {"message": "ok"}
        invalid = client.post("/contract", json={})
        assert invalid.status_code == 422
        assert "/contract" in client.get("/openapi.json").json()["paths"]
        with client.websocket_connect("/ws") as socket:
            socket.send_text("test")
            assert socket.receive_text() == "test"
