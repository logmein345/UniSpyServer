"""Redis outage regressions without a configured Redis host or credentials."""
import ast
import threading
from pathlib import Path
from typing import Callable, final
from unittest import TestCase
from unittest.mock import Mock, patch

import abc
from redis import Redis
from redis.exceptions import ConnectionError, TimeoutError


def load_broker():
    root = Path("src")
    base_path = root / "frontends/gamespy/library/abstractions/brocker.py"
    broker_path = root / "backends/library/networks/redis_brocker.py"
    ns = dict(
        abc=abc, final=final, Callable=Callable, threading=threading,
        Redis=Redis, ConnectionError=ConnectionError, TimeoutError=TimeoutError,
        GLOBAL_LOGGER=Mock(),
    )
    for path in (base_path, broker_path):
        tree = ast.parse(path.read_text())
        nodes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), ns)
    # Shorten only the delay; the actual worker and stop event are exercised.
    ns["_RECONNECT_DELAY"] = 0.01
    return ns


class RedisSubscriberRecoveryTests(TestCase):
    def setUp(self):
        self.ns = load_broker()
        self.logger = self.ns["GLOBAL_LOGGER"]
        self.client = Mock()
        self.delivered = threading.Event()
        self.messages = []

        def receive(message):
            self.messages.append(message)
            self.delivered.set()

        self.broker = self.ns["RedisBrocker"]("test-channel", "redis://unused", receive)
        patcher = patch.object(Redis, "from_url", return_value=self.client)
        self.from_url = patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.broker.unsubscribe)

    def subscriber(self, reads=(), subscribe_error=None):
        sub = Mock()
        if subscribe_error:
            sub.subscribe.side_effect = subscribe_error
        iterator = iter(reads)

        def read(timeout):
            # After programmed responses, block briefly like a real poll.
            outcome = next(iterator, None)
            if isinstance(outcome, Exception):
                raise outcome
            if outcome is None:
                self.broker._stop_event.wait(0.01)
            return outcome

        sub.get_message.side_effect = read
        return sub

    def test_initial_unavailability_then_subscribes(self):
        first = self.subscriber(subscribe_error=ConnectionError("offline"))
        second = self.subscriber([
            {"type": "subscribe", "data": 1},
            {"type": "message", "data": b"after startup"},
        ])
        self.client.pubsub.side_effect = [first, second]
        self.broker.subscribe()
        self.assertTrue(self.delivered.wait(2))
        self.assertEqual(self.messages, ["after startup"])
        self.assertTrue(self.broker.is_started)
        first.close.assert_called_once()
        second.subscribe.assert_called_once_with("test-channel")
        self.logger.info.assert_called_once_with("Redis subscriber test-channel recovered.")

    def test_runtime_disconnect_and_repeated_failure_recreates_subscription(self):
        first = self.subscriber([{"type": "subscribe", "data": 1}, ConnectionError()])
        second = self.subscriber(subscribe_error=TimeoutError())
        third = self.subscriber([
            {"type": "subscribe", "data": 1},
            {"type": "message", "data": b"after restart"},
        ])
        self.client.pubsub.side_effect = [first, second, third]
        self.broker.subscribe()
        self.assertTrue(self.delivered.wait(2))
        self.assertEqual(self.messages, ["after restart"])
        self.assertEqual(self.client.pubsub.call_count, 3)
        self.assertEqual(self.logger.warn.call_count, 2)
        for sub in (first, second, third):
            sub.subscribe.assert_called_once_with("test-channel")
        self.broker.unsubscribe()
        for sub in (first, second, third):
            sub.close.assert_called_once()
        self.assertFalse(self.broker.is_started)

    def test_unsubscribe_interrupts_retry_and_prevents_reconnect(self):
        failed = self.subscriber(subscribe_error=ConnectionError())
        retrying = threading.Event()
        self.logger.warn.side_effect = lambda *_: retrying.set()
        self.client.pubsub.return_value = failed
        self.ns["_RECONNECT_DELAY"] = 60
        self.broker.subscribe()
        self.assertTrue(retrying.wait(2))
        self.broker.unsubscribe()
        self.assertEqual(self.client.pubsub.call_count, 1)
        failed.close.assert_called_once()
        self.assertFalse(self.broker.is_started)

    def test_duplicate_subscribe_does_not_start_duplicate_worker(self):
        sub = self.subscriber([{"type": "message", "data": b"one"}])
        self.client.pubsub.return_value = sub
        self.broker.subscribe()
        self.assertTrue(self.delivered.wait(2))
        self.broker.subscribe()
        self.assertEqual(self.client.pubsub.call_count, 1)
        self.assertEqual(self.messages, ["one"])
        self.from_url.assert_called_once_with(
            "redis://unused", socket_timeout=5, socket_connect_timeout=5
        )

    def test_subscribe_again_after_unsubscribe(self):
        first = self.subscriber([{"type": "message", "data": b"first"}])
        second = self.subscriber([{"type": "message", "data": b"second"}])
        self.client.pubsub.side_effect = [first, second]
        self.broker.subscribe()
        self.assertTrue(self.delivered.wait(2))
        self.broker.unsubscribe()
        self.delivered.clear()
        self.broker.subscribe()
        self.assertTrue(self.delivered.wait(2))
        self.assertEqual(self.messages, ["first", "second"])
        self.broker.unsubscribe()
        first.close.assert_called_once()
        second.close.assert_called_once()

    def test_publish_error_is_not_swallowed_or_replayed(self):
        self.client.pubsub.return_value = self.subscriber()
        self.broker.subscribe()
        self.client.publish.side_effect = ConnectionError()
        with self.assertRaises(ConnectionError):
            self.broker.publish_message("event")
        self.client.publish.assert_called_once_with("test-channel", "event")
