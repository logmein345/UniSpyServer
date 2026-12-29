"""Exercise the real launcher classes and scheduler without live services."""
import ast
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import final
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

import requests
import schedule


class UniSpyException(Exception):
    def __init__(self, message):
        self.message = message


def load_launcher():
    path = Path("src/frontends/gamespy/library/abstractions/server_launcher.py")
    # Avoid loading global configuration, network listeners and file loggers.
    # Execute the actual classes and timeout constant, not a copy of their logic.
    tree = ast.parse(path.read_text())
    nodes = [
        node for node in tree.body
        if isinstance(node, ast.ClassDef)
        or (isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name)
                    and target.id == "_HEARTBEAT_TIMEOUT"
                    for target in node.targets))
    ]
    ns = dict(
        final=final, schedule=schedule, requests=requests,
        UniSpyException=UniSpyException, NetworkServerBase=object,
        ClientBase=object, ServerConfig=object, LogWriter=object,
        CONFIG=SimpleNamespace(
            backend=SimpleNamespace(url="http://backend.invalid:8080"),
            unittest=SimpleNamespace(is_collect_request=False),
            servers={},
        ),
    )
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), ns)
    return ns


def response(status=200, data=None):
    result = Mock(status_code=status)
    result.json.return_value = {"message": "ok"} if data is None else data
    return result


class FrontendRecoveryTests(TestCase):
    def setUp(self):
        schedule.clear()
        self.addCleanup(schedule.clear)
        self.ns = load_launcher()
        self.service_type = self.ns["ServiceBase"]
        self.factory_type = self.ns["ServicesFactory"]
        self.config = self.ns["CONFIG"]

    def service(self, name="one"):
        self.config.servers[name] = Mock()
        self.config.servers[name].model_dump_json.return_value = '{"name":"' + name + '"}'
        with patch.object(self.service_type, "_create_logger"), \
             patch.object(self.service_type, "_create_network_server"):
            service = self.service_type(name, object, object)
        service._logger = Mock()
        service._network_server = Mock()
        return service

    def run_due_jobs(self):
        for job in schedule.jobs:
            job.next_run = datetime.now() - timedelta(seconds=1)
        schedule.run_pending()

    def test_failed_start_enters_scheduler_and_recovers(self):
        service = self.service()
        factory = self.factory_type([service])
        with patch.object(factory, "_ServicesFactory__show_unispy_logo"), \
             patch.object(factory, "_keep_running") as loop, \
             patch.object(requests, "post", side_effect=[
                 requests.ConnectionError(), response(),
             ]) as post:
            factory.start()
            loop.assert_called_once()
            service._network_server.start.assert_called_once()
            self.assertEqual(len(schedule.jobs), 1)
            self.assertEqual(schedule.jobs[0].interval, 30)
            self.assertTrue(service._heartbeat_failed)
            self.run_due_jobs()
            self.assertEqual(post.call_count, 2)
            self.assertFalse(service._heartbeat_failed)
            service._logger.info.assert_called_once_with("Backend heartbeat recovered.")

    def test_periodic_outage_timeout_and_recovery(self):
        service = self.service()
        with patch.object(requests, "post", side_effect=[
            response(), requests.ReadTimeout(), requests.ConnectTimeout(), response(), response(),
        ]) as post:
            self.factory_type([service])._run_post_tasks()
            for _ in range(4):
                self.run_due_jobs()
            self.assertEqual(post.call_count, 5)
            self.assertEqual(service._logger.warn.call_count, 2)
            service._logger.info.assert_called_once_with("Backend heartbeat recovered.")
            self.assertFalse(service._heartbeat_failed)
            for call in post.call_args_list:
                self.assertEqual(call.kwargs["timeout"], (3, 5))
                self.assertEqual(call.kwargs["data"], '{"name":"one"}')
                self.assertEqual(call.kwargs["headers"], {"Content-Type": "application/json"})

    def test_one_failed_service_does_not_skip_another(self):
        first = self.service("first")
        second = self.service("second")
        with patch.object(requests, "post", side_effect=[
            requests.ConnectionError(), response(), response(), response(),
        ]) as post:
            self.factory_type([first, second])._run_post_tasks()
            self.assertEqual(post.call_count, 2)
            self.assertTrue(first._heartbeat_failed)
            self.assertFalse(second._heartbeat_failed)
            self.run_due_jobs()
            self.assertEqual(post.call_count, 4)
            self.assertFalse(first._heartbeat_failed)

    def test_http_error_invalid_json_and_non_object_do_not_kill_scheduler(self):
        invalid = response()
        invalid.json.side_effect = ValueError("sensitive response")
        service = self.service()
        with patch.object(requests, "post", side_effect=[
            response(503, {"message": "secret"}), invalid,
            response(data=["not", "object"]), response(),
        ]):
            self.factory_type([service])._run_post_tasks()
            for _ in range(3):
                self.run_due_jobs()
            self.assertFalse(service._heartbeat_failed)
            self.assertEqual(service._logger.warn.call_count, 3)
            self.assertNotIn("secret", str(service._logger.warn.call_args_list))
            self.assertNotIn("sensitive response", str(service._logger.warn.call_args_list))

    def test_request_capture_mode_skips_network(self):
        service = self.service()
        self.config.unittest.is_collect_request = True
        with patch.object(requests, "post") as post:
            self.factory_type([service])._run_post_tasks()
            self.run_due_jobs()
            post.assert_not_called()

    def test_unexpected_programming_error_is_not_silently_swallowed(self):
        service = self.service()
        with patch.object(service, "_connect_to_backend", side_effect=AttributeError("bug")):
            with self.assertRaises(AttributeError):
                service._post_task()
