import asyncio
import logging
from fastapi import WebSocket, WebSocketDisconnect

from frontends.gamespy.library.log.log_manager import GLOBAL_LOGGER


class WebsocketManager:
    """
    current: single server mode
    client1 -> frontend1 -> backend1 (rest api)
    client2 <-  |        <-
    client3 <-  |
    """

    """
    future: distributed mode
    client1 -> frontend1 -> backend1 (rest api)
    client2 <- |         <-
    client3 <- |          
                            -> (websocket) -> redis
    client2 -> frontend2 <- backend2    <-   |
    client3 -> frontend3 <- backend3    <-   |
    client4 -> frontend4 <- backend4    <-   |
    """
    client_pool: dict[str, WebSocket]
    logger: logging.Logger

    def __init__(self) -> None:
        self.client_pool = {}
        self._event_loop = None
        self.logger = logging.getLogger("backend")

    def get_address_str(self, ws: WebSocket) -> str:
        assert ws.client is not None
        ws_address = f"{ws.client.host}:{ws.client.port}"
        return ws_address

    def connect(self, ws: WebSocket):
        assert ws.client is not None
        ws_address = self.get_address_str(ws)
        self.client_pool[ws_address] = ws

    def disconnect(self, ws: WebSocket):
        assert ws.client is not None
        ws_address = self.get_address_str(ws)
        if ws_address in self.client_pool:
            del self.client_pool[ws_address]

    def get_websocket(self, ws_address: str) -> WebSocket | None:
        if ws_address in self.client_pool:
            return self.client_pool[ws_address]

    def broadcast(self, message: str):
        self._broadcast(message, list(self.client_pool.values()))

    def _broadcast(self, message: str, wss: list[WebSocket]):
        loop = self._event_loop
        if loop is None or loop.is_closed() or not loop.is_running():
            self.logger.warning("WebSocket event loop unavailable")
            return
        self.logger.info(f"[cast] [send] {message}")
        for ws in wss:
            future = asyncio.run_coroutine_threadsafe(
                ws.send_json(message), loop
            )
            future.add_done_callback(self._check_send_result)

    def _check_send_result(self, future):
        try:
            future.result()
        except Exception:
            self.logger.exception("WebSocket send failed")

    def broadcast_except(self, message: str, wss: list[WebSocket], except_ip: list[str]):
        filtered_wss = []
        for ws in wss:
            assert ws.client is not None
            if ws.client.host not in except_ip:
                filtered_wss.append(ws)
        self._broadcast(message, filtered_wss)

    async def process_websocket(self, ws: WebSocket):
        """
        process websocket connection here
        """
        self._event_loop = asyncio.get_running_loop()
        await ws.accept()
        if isinstance(ws, WebSocket) and ws.client is not None:
            self.connect(ws)
        try:
            while True:
                _ = await ws.receive_json()
        except WebSocketDisconnect:
            if ws.client is not None:
                # remove chat info by websocket
                self.disconnect(ws)
                GLOBAL_LOGGER.info(
                    f"websocket client: [{ws.client.host}:{ws.client.port} is disconnected")
