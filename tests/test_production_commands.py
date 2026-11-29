"""Operator commands must isolate secrets and never silently overwrite state."""
import importlib.util
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location("production_ops", Path(__file__).parents[1] / "scripts/production.py")
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)


@pytest.mark.parametrize("dashboard_status, dashboard_target, passes", [
    (307, "/login?from=%2Fconsole", True),
    (200, "", False),
    (307, "https://other.example/login?from=%2Fconsole", False),
])
def test_public_check_requires_protected_dashboard(monkeypatch, dashboard_status, dashboard_target, passes):
    origin = "https://app.example.com"
    routes = {
        origin + "/": (200, {
            "Content-Type": "text/html",
            "Strict-Transport-Security": "max-age=31536000",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'",
            "X-Frame-Options": "DENY",
            "X-Content-Type-Options": "nosniff",
        }),
        origin + "/login": (200, {}),
        origin + "/console": (dashboard_status, {"Location": dashboard_target}),
        origin + "/api/control/workloads": (401, {}),
        "http://app.example.com/": (308, {"Location": origin + "/"}),
    }
    def open_route(url, *, timeout):
        status, headers = routes[url]
        if status >= 300:
            raise ops.urllib.error.HTTPError(url, status, "test response", headers, None)
        return nullcontext(SimpleNamespace(status=status, headers=headers))

    monkeypatch.setattr(ops.urllib.request, "build_opener", lambda *handlers: SimpleNamespace(open=open_route))
    if passes:
        ops.public_check(origin)
    else:
        with pytest.raises(ValueError, match="Unexpected anonymous response from /console"):
            ops.public_check(origin)


def test_init_keeps_local_settings_and_refuses_secret_overwrite(tmp_path, monkeypatch):
    state = tmp_path / ".production"
    monkeypatch.setattr(ops, "STATE", state)
    evaluation = tmp_path / ".env"
    evaluation.write_text("local-settings")
    ops.initialize("app.example.com", "ops@example.com", "agent.example.com", "commit-123")
    secret = (state / "database-password").read_text()
    assert len(secret) == 64
    assert secret != (state / "application-password").read_text()
    assert evaluation.read_text() == "local-settings"
    with pytest.raises(ValueError, match="not overwriting"):
        ops.initialize("app.example.com", "ops@example.com", "agent.example.com", "commit-456")
    assert (state / "database-password").read_text() == secret


@pytest.mark.parametrize("host", ["*.example.com", "https://agent.example.com", "localhost", "agent.example.com\nINJECT=1", "agent.example.com:443"])
def test_init_rejects_ambiguous_or_injected_hosts(tmp_path, monkeypatch, host):
    monkeypatch.setattr(ops, "STATE", tmp_path / "state")
    with pytest.raises(ValueError):
        ops.initialize("app.example.com", "ops@example.com", host, "release-1")


def test_compose_commands_always_select_the_production_project(monkeypatch):
    calls = []
    monkeypatch.setattr(ops.subprocess, "run", lambda command, **kwargs: calls.append(command))
    ops.run("stop")
    assert calls[0][0:4] == ["docker", "compose", "-p", "vigilai-production"]
    assert "down" not in calls[0] and "-v" not in calls[0]


def test_start_checks_dependencies_and_does_not_build_or_migrate(tmp_path, monkeypatch):
    state = tmp_path / ".production"
    state.mkdir()
    (state / ".env").write_text("VIGILAI_DOMAIN=app.example.com\n")
    (state / "worker-token").write_text("test-token")
    monkeypatch.setattr(ops, "STATE", state)
    # Exercise Linux orchestration without starting Docker on the test machine.
    monkeypatch.setattr(ops, "os", SimpleNamespace(name="posix"))
    monkeypatch.setattr("sys.argv", ["production.py", "start"])
    calls = []
    monkeypatch.setattr(ops, "run", lambda *args, **kwargs: calls.append(args))
    ops.main()
    assert calls[0] == ("config", "--quiet")
    assert calls[1] == ("up", "-d", "--wait", "postgres")
    assert calls[2][-1] == "check"
    assert "validate" in calls[3]
    assert calls[4] == ("up", "-d", "--wait")
    assert "reload" in calls[5]
    assert not any("build" in call or call[-1] == "migrate" for call in calls)


def test_start_refuses_missing_worker_credentials(tmp_path, monkeypatch):
    state = tmp_path / ".production"
    state.mkdir()
    (state / ".env").write_text("VIGILAI_DOMAIN=app.example.com\n")
    monkeypatch.setattr(ops, "STATE", state)
    monkeypatch.setattr(ops, "os", SimpleNamespace(name="posix"))
    monkeypatch.setattr("sys.argv", ["production.py", "start"])
    calls = []
    monkeypatch.setattr(ops, "run", lambda *args, **kwargs: calls.append(args))
    with pytest.raises(SystemExit):
        ops.main()
    assert calls == []
