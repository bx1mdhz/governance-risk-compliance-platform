import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db as dbmod  # noqa: E402
import demo_data  # noqa: E402
import frameworks as fw  # noqa: E402

TODAY = "2026-12-21"


@pytest.fixture()
def conn(tmp_path):
    connection = dbmod.get_db(str(tmp_path / "test.db"))
    yield connection
    connection.close()


@pytest.fixture()
def demo_conn(conn):
    demo_data.load_demo(conn, TODAY)
    return conn


@pytest.fixture()
def make_framework(conn):
    counter = {"n": 0}

    def _make(code=None, name=None, **kwargs):
        counter["n"] += 1
        n = counter["n"]
        kwargs.setdefault("owner", "Owner One")
        return fw.create_framework(conn, code or f"FW{n}",
                                   name or f"Framework {n}", **kwargs)
    return _make


@pytest.fixture()
def make_control(conn, make_framework):
    counter = {"n": 0}
    framework = {"id": None}

    def _make(framework_id=None, code=None, title=None, **kwargs):
        counter["n"] += 1
        n = counter["n"]
        if framework_id is None:
            if framework["id"] is None:
                framework["id"] = make_framework()
            framework_id = framework["id"]
        kwargs.setdefault("owner", "Owner One")
        return fw.create_control(conn, framework_id, code or f"C.{n}",
                                 title or f"Control {n}", **kwargs)
    return _make
