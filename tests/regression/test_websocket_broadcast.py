import ast
import asyncio
from pathlib import Path
from threading import Thread
from types import SimpleNamespace
from unittest.mock import Mock

def test_worker_broadcast_uses_serving_loop():
    path = Path("src/backends/library/networks/ws_manager.py")
    tree = ast.parse(path.read_text())
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_broadcast")
    scope = {"asyncio": asyncio, "WebSocket": object}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(path), "exec"), scope)
    async def exercise():
        event = asyncio.Event()
        received = []
        async def send_json(message):
            received.append(message)
            event.set()
        obj = SimpleNamespace(_event_loop=asyncio.get_running_loop(), logger=Mock(), _check_send_result=lambda f: f.result())
        worker = Thread(target=scope["_broadcast"], args=(obj, "test", [SimpleNamespace(send_json=send_json)]))
        worker.start()
        worker.join(timeout=2)
        assert not worker.is_alive()
        await asyncio.wait_for(event.wait(), timeout=2)
        assert received == ["test"]
    asyncio.run(exercise())
