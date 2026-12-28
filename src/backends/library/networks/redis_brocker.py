import threading
from typing import Callable

from redis import Redis
from redis.exceptions import ConnectionError, TimeoutError

from frontends.gamespy.library.abstractions.brocker import BrockerBase
from frontends.gamespy.library.configs import CONFIG
from frontends.gamespy.library.log.log_manager import GLOBAL_LOGGER


_RECONNECT_DELAY = 5


class RedisBrocker(BrockerBase):
    _client: Redis

    def __init__(self, name: str, url: str, call_back_func: Callable | None):
        super().__init__(name, url, call_back_func)
        self._stop_event = threading.Event()
        self._lifecycle_lock = threading.Lock()
        self._worker: threading.Thread | None = None

    def subscribe(self):
        with self._lifecycle_lock:
            if self._worker is not None and self._worker.is_alive():
                return
            self._stop_event.clear()
            self._client = Redis.from_url(
                self.url, socket_timeout=5, socket_connect_timeout=5
            )
            self.is_started = True
            self._worker = threading.Thread(target=self.get_message)
            self._worker.start()

    def get_message(self):
        recovering = False
        try:
            while not self._stop_event.is_set():
                subscriber = self._client.pubsub()
                try:
                    subscriber.subscribe(self._name)
                    while not self._stop_event.is_set():
                        m = subscriber.get_message(timeout=1)
                        if m is None or self._stop_event.is_set():
                            continue
                        if m.get("type") == "subscribe":
                            if recovering:
                                GLOBAL_LOGGER.info(
                                    f"Redis subscriber {self._name} recovered."
                                )
                                recovering = False
                            continue
                        if m.get("type") != "message":
                            continue
                        if not isinstance(m.get("data"), bytes):
                            continue
                        msg = m["data"].decode("utf-8")
                        threading.Thread(target=self.receive_message,
                                         args=[msg]).start()
                except (ConnectionError, TimeoutError) as exc:
                    if not self._stop_event.is_set():
                        recovering = True
                        GLOBAL_LOGGER.warn(
                            f"Redis subscriber {self._name} disconnected "
                            f"({type(exc).__name__}); will retry."
                        )
                finally:
                    # Only the receiving thread owns/closes its PubSub connection.
                    subscriber.close()
                self._stop_event.wait(_RECONNECT_DELAY)
        finally:
            self.is_started = False

    def unsubscribe(self):
        with self._lifecycle_lock:
            self._stop_event.set()
            if self._worker is not None:
                self._worker.join()
                self._worker = None
            self.is_started = False

    def publish_message(self, message: str):
        assert isinstance(message, str)
        self._client.publish(self._name, message)


if __name__ == "__main__":
    brocker = RedisBrocker("master", CONFIG.redis.url, print)
    brocker.subscribe()
