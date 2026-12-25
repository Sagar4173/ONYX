import pytest

from services.security.security_boundary_engine import (
    ResourceLimits,
    SecurityBoundaryEngine,
)


class _FakeContainer:
    def __init__(self, *, wait_error=None, status_code=0, logs=b""):
        self._wait_error = wait_error
        self._status_code = status_code
        self._logs = logs
        self.removed = False

    def wait(self, timeout=None):
        if self._wait_error is not None:
            raise self._wait_error
        return {"StatusCode": self._status_code}

    def logs(self):
        return self._logs

    def stats(self, stream=False):
        return {"memory": {"max_usage": 0}}

    def remove(self):
        self.removed = True


class _FakeContainers:
    def __init__(self, container):
        self._container = container

    def run(self, *args, **kwargs):
        return self._container


class _FakeDockerClient:
    def __init__(self, container):
        self.containers = _FakeContainers(container)


class _FakeDockerModule:
    class types:
        @staticmethod
        def Ulimit(**kwargs):
            return kwargs


def _engine_with_container(tmp_path, monkeypatch, container):
    engine = SecurityBoundaryEngine(data_dir=str(tmp_path / "boundaries"))
    engine.docker_client = _FakeDockerClient(container)
    engine.docker_available = True
    monkeypatch.setattr(
        "utils.lazy_imports.try_import_docker",
        lambda: _FakeDockerModule,
    )
    return engine


@pytest.mark.asyncio
async def test_container_timeout_returns_resource_limit_result(tmp_path, monkeypatch):
    container = _FakeContainer(wait_error=TimeoutError("timed out"))
    engine = _engine_with_container(tmp_path, monkeypatch, container)

    result, usage = await engine._execute_in_container(
        "exec-1",
        "rule",
        "regex",
        [],
        ResourceLimits(timeout_total=1),
    )

    assert result["killed"] is True
    assert "resource limit" in result["error"]
    assert usage.killed_by_limit is True
    assert "Timeout or resource limit" in usage.kill_reason
