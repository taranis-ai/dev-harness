import pytest


@pytest.fixture(autouse=True)
def isolate_desktop_session(monkeypatch):
    for key in ('DBUS_SESSION_BUS_ADDRESS', 'DISPLAY', 'WAYLAND_DISPLAY'):
        monkeypatch.delenv(key, raising=False)
