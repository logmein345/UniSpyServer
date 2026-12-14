from socket import inet_ntoa

from frontends.gamespy.protocols.server_browser.v2.abstractions.contracts import (
    AdHocRequestBase,
    ServerListUpdateOptionRequestBase,
)
from frontends.gamespy.protocols.server_browser.v2.aggregations.enums import (
    RequestType,
    ServerListUpdateOption,
)
from frontends.gamespy.protocols.server_browser.v2.aggregations.exceptions import SBException


class ServerListRequest(ServerListUpdateOptionRequestBase):
    def parse(self) -> None:
        self.command_name = RequestType(self.raw_request[0])
        if self.command_name != RequestType.SERVER_LIST_REQUEST:
            raise SBException("raw request is not valid server list request")
        self.request_version = int(self.raw_request[2])
        self.protocol_version = int(self.raw_request[3])
        self.encoding_version = int(self.raw_request[4])
        self.game_version = int.from_bytes(self.raw_request[5:9], "little")

        remain_data = self.raw_request[9:]
        dev_game_name_index = remain_data.index(0)
        self.dev_game_name = remain_data[:dev_game_name_index].decode()
        remain_data = remain_data[dev_game_name_index + 1:]
        game_name_index = remain_data.index(0)
        self.game_name = remain_data[:game_name_index].decode()
        remain_data = remain_data[game_name_index + 1:]
        self.client_challenge = remain_data[:8].decode()
        remain_data = remain_data[8:]

        filter_index = remain_data.index(0)
        if filter_index > 0:
            self.filter = remain_data[:filter_index].decode()
        remain_data = remain_data[filter_index + 1:]

        keys_index = remain_data.index(0)
        self.keys = remain_data[1:keys_index].decode().split("\\")
        remain_data = remain_data[keys_index + 1:]

        byte_update_options = remain_data[:4]
        self.update_option = ServerListUpdateOption(
            int.from_bytes(byte_update_options))
        remain_data = remain_data[4:]

        if self.update_option & ServerListUpdateOption.ALTERNATE_SOURCE_IP:
            self.source_ip = inet_ntoa(remain_data[:4])
            remain_data = remain_data[4:]

        if self.update_option & ServerListUpdateOption.LIMIT_RESULT_COUNT:
            if len(remain_data) != 4:
                raise SBException("The max number of server is incorrect.")
            self.max_servers = int(remain_data[:4][::-1])


class SendMessageRequest(AdHocRequestBase):
    client_message: bytes
    natneg_cookie: int

    def __init__(self, raw_request: bytes | None = None) -> None:
        if raw_request is not None:
            super().__init__(raw_request)

    def parse(self) -> None:
        super().parse()

        if self.request_length != len(self.raw_request):
            raise SBException("Incomplete SendMessage packet")

        if len(self.raw_request) <= 9:
            raise SBException("Empty SendMessage payload")

        self.client_message = self.raw_request[9:]
        self.natneg_cookie = 0

        # Extract the cookie from NAT negotiation messages.
        if self.client_message.startswith(bytes.fromhex("FDFC1E666AB2")):
            if len(self.client_message) < 10:
                raise SBException("Incomplete NAT negotiation cookie")

            self.natneg_cookie = int.from_bytes(
                self.client_message[6:10], "big"
            )

    def to_dict(self) -> dict:
        import base64

        result = super().to_dict()
        result["client_message"] = (
            "base64:" +
            base64.b64encode(
                self.client_message
            ).decode("ascii")
        )
        return result



class ServerInfoRequest(AdHocRequestBase):
    pass
