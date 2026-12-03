"""Explicit timestamp edits survive the update's automatic stamp."""

import re

import pytest
from typer.testing import CliRunner

from pyrite.cli import app
from pyrite.storage.file_operations import Set

OLD = b"updated_at: 2020-01-02T00:00:00Z\n"
NEW_VALUE = "2001-02-03T04:05:06Z"
NEW = f"updated_at: {NEW_VALUE}\n".encode()


@pytest.fixture
def timestamped_note(kb_configs):
    kb = kb_configs["research_kb"]
    path = kb.path / "timestamped-note.md"
    path.write_bytes(
        b"---\nid: timestamped-note\ntype: note\ntitle: Before\n" + OLD + b"---\n\nBody.\n"
    )
    return kb.name, path


@pytest.mark.parametrize(
    ("request_kind", "stamp"),
    [
        pytest.param("field", NEW, marks=pytest.mark.control(reason="direct fields already won")),
        ("unset", b""),
        ("set-op", NEW),
        ("same-instant-op", OLD),
        pytest.param(
            "omit", None, marks=pytest.mark.control(reason="ordinary edits already stamp")
        ),
    ],
)
def test_update_respects_explicit_updated_at(kb_service, timestamped_note, request_kind, stamp):
    kb, path = timestamped_note
    before = path.read_bytes()
    if request_kind == "field":
        kb_service.update(path.stem, kb, {"title": "After", "updated_at": NEW_VALUE})
    elif request_kind == "unset":
        kb_service.update(path.stem, kb, {"title": "After"}, unset=["updated_at"])
    elif request_kind in ("set-op", "same-instant-op"):
        value = NEW_VALUE if request_kind == "set-op" else "2020-01-02T00:00:00+00:00"
        kb_service.apply_operations(
            path.stem, kb, [Set("updated_at", value), Set("title", "After")]
        )
    else:
        kb_service.update(path.stem, kb, {"title": "After"})

    after = path.read_bytes()
    if stamp is None:
        match = re.search(rb"^updated_at: [^\n]+\n", after, re.MULTILINE)
        assert match is not None
        stamp = match.group()
        assert stamp != OLD
    assert after == before.replace(b"title: Before\n", b"title: After\n").replace(OLD, stamp)


def test_cli_unset_updated_at(pyrite_config, timestamped_note, monkeypatch):
    kb, path = timestamped_note
    before = path.read_bytes()
    monkeypatch.setattr("pyrite.cli.context.load_config", lambda: pyrite_config)

    result = CliRunner().invoke(
        app, ["update", path.stem, "-k", kb, "--unset", "updated_at", "-f", "title=After"]
    )

    assert result.exit_code == 0, result.output
    assert path.read_bytes() == before.replace(b"title: Before\n", b"title: After\n").replace(
        OLD, b""
    )
