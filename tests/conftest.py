import pytest


@pytest.fixture(autouse=True)
def isolate_desktop_session(monkeypatch):
    monkeypatch.setenv('DEV_HARNESS_NO_NOTIFY', '1')
    for key in ('DBUS_SESSION_BUS_ADDRESS', 'DISPLAY', 'WAYLAND_DISPLAY'):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def harness_root(tmp_path):
    root = tmp_path / 'harness'
    (root / 'workflows').mkdir(parents=True)
    for role in ('reviewer', 'security', 'tester'):
        skill = root / 'skills' / role / 'SKILL.md'
        skill.parent.mkdir(parents=True)
        skill.write_text(f'---\nname: {role}\ndescription: Discovery only.\n---\n\n{role}\n')
    return root
