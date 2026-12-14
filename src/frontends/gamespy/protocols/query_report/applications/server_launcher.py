import base64
import ipaddress
import json
import secrets
import threading

from websockets.sync.client import connect

from frontends.gamespy.library.abstractions.server_launcher import (
    ServicesFactory,
    ServiceBase,
)
from frontends.gamespy.library.configs import CONFIG
from frontends.gamespy.library.network.udp_handler import UdpServer
from frontends.gamespy.protocols.query_report.applications.client import Client


class RelayUdpServer(UdpServer):

    def start(self):
        super().start()

        self._relay_stop = threading.Event()
        self._relay_thread = threading.Thread(
            target=self._relay_loop,
            name="qr-natneg-relay",
            daemon=True,
        )
        self._relay_thread.start()

    def stop(self):
        self._relay_stop.set()
        super().stop()

    def _relay_loop(self):
        url = (
            CONFIG.backend.url
            .replace("https://", "wss://", 1)
            .replace("http://", "ws://", 1)
            .rstrip("/")
            + "/GameSpy/QueryReport/ws"
        )

        while not self._relay_stop.is_set():
            try:
                with connect(
                    url,
                    open_timeout=5,
                    close_timeout=2,
                    max_size=65536,
                ) as ws:

                    self._logger.info(
                        "QR relay WebSocket connected"
                    )

                    while not self._relay_stop.is_set():
                        try:
                            message = ws.recv(timeout=2)
                        except TimeoutError:
                            continue

                        try:
                            self._relay_message(message)
                        except Exception as exc:
                            self._logger.warn(
                                f"QR relay rejected message: {exc}"
                            )

            except Exception as exc:
                if not self._relay_stop.is_set():
                    self._logger.warn(
                        f"QR relay disconnected: {exc}"
                    )
                    self._relay_stop.wait(5)

    def _relay_message(self, message):
        data = json.loads(message)

        # Backend send_json() may wrap a JSON string.
        if isinstance(data, str):
            data = json.loads(data)

        if not isinstance(data, dict):
            raise ValueError("Invalid relay message")

        if str(data["target_query_report_id"]) != str(
            self._config.server_id
        ):
            return

        ip = ipaddress.IPv4Address(
            data["target_ip_address"]
        )

        if not ip.is_global:
            raise ValueError("Non-public destination")

        port = int(data["target_port"])
        instant_key = int(data["instant_key"])

        if not 1 <= port <= 65535:
            raise ValueError("Invalid target port")

        if not 0 <= instant_key <= 0xFFFFFFFF:
            raise ValueError("Invalid instant key")

        encoded = data["natneg_message"]

        if not encoded.startswith("base64:"):
            raise ValueError("Unsupported payload encoding")

        payload = base64.b64decode(
            encoded[7:], validate=True
        )

        if not 1 <= len(payload) <= 1400:
            raise ValueError("Invalid payload length")

        message_key = secrets.randbits(32)

        packet = (
            b"\xfe\xfd\x06"
            + instant_key.to_bytes(4, "big")
            + message_key.to_bytes(4, "little")
            + payload
        )

        self._server.socket.sendto(
            packet, (str(ip), port)
        )

        self._logger.info(
            f"QR relay delivered to {ip}:{port} "
            f"payload_length={len(payload)} "
            f"message_key={message_key}"
        )


class Service(ServiceBase):

    def __init__(self) -> None:
        super().__init__(
            config_name="QueryReport",
            client_cls=Client,
            network_server_cls=RelayUdpServer,
        )


if __name__ == "__main__":
    from frontends.gamespy.library.extentions.debug_helper import (
        DebugHelper,
    )

    qr = Service()
    helper = DebugHelper(
        "./frontends/", ServicesFactory([qr])
    )
    helper.start()
