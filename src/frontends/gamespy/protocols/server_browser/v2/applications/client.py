from typing import TYPE_CHECKING
from threading import RLock
from frontends.gamespy.library.abstractions.client import ClientBase, ClientInfoBase
from frontends.gamespy.library.abstractions.connections import ConnectionBase
from frontends.gamespy.library.abstractions.enctypt_base import EncryptBase
from frontends.gamespy.library.configs import ServerConfig
from frontends.gamespy.library.log.log_manager import LogWriter
from frontends.gamespy.protocols.server_browser.v2.aggregations.encryption import EnctypeX
from frontends.gamespy.protocols.server_browser.v2.aggregations.enums import ServerListUpdateOption
if TYPE_CHECKING:
    from frontends.gamespy.library.abstractions.switcher import SwitcherBase


class ClientInfo(ClientInfoBase):
    game_secret_key: str
    client_challenge: str
    search_type: ServerListUpdateOption
    game_name: str


class Client(ClientBase):
    is_log_raw: bool
    info: ClientInfo
    crypto: EnctypeX | None

    def __init__(self, connection: ConnectionBase, server_config: ServerConfig, logger: LogWriter):
        super().__init__(connection, server_config, logger)
        self.is_log_raw = True
        self.info = ClientInfo()
        self._receive_buffer = bytearray()
        self._stream_lock = RLock()

    def send(self, response):
        # Serialize encryption and socket writes on this connection.
        with self._stream_lock:
            super().send(response)

    def on_received(self, buffer: bytes) -> None:
        if not isinstance(buffer, bytes):
            raise TypeError("SBv2 receive buffer must be bytes")

        self._receive_buffer.extend(buffer)

        while len(self._receive_buffer) >= 2:
            packet_length = int.from_bytes(
                self._receive_buffer[:2], "big"
            )

            if packet_length < 3:
                self.log_error(
                    f"Invalid SBv2 packet length: {packet_length}"
                )
                self._receive_buffer.clear()
                self.connection.disconnect()
                return

            if len(self._receive_buffer) < packet_length:
                self.log_debug(
                    f"SBv2 partial packet: "
                    f"{len(self._receive_buffer)}/{packet_length} bytes"
                )
                return

            packet = bytes(
                self._receive_buffer[:packet_length]
            )
            del self._receive_buffer[:packet_length]

            with self._stream_lock:
                super().on_received(packet)


    def _create_switcher(self, buffer: bytes) -> "SwitcherBase":
        from frontends.gamespy.protocols.server_browser.v2.applications.switcher import Switcher
        return Switcher(self, buffer)
