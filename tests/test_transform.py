"""Test untuk runner SQL transform."""

from stock_pipeline.transform import (
    apply_sql_file,
    list_transform_files,
    strip_psql_meta_commands,
)


class RecordingConnection:
    """Koneksi palsu yang mencatat SQL dan pemakaian transaksi."""

    def __init__(self) -> None:
        self.events: list[str] = []

    def transaction(self):
        return self

    def __enter__(self):
        self.events.append("begin")
        return self

    def __exit__(self, *exc_info):
        self.events.append("commit" if exc_info[0] is None else "rollback")
        return False

    def execute(self, sql: str) -> None:
        self.events.append(sql)


def test_files_are_sorted_by_name_and_only_sql(tmp_path):
    for name in ["02_second.sql", "01_first.sql", "README.md"]:
        (tmp_path / name).write_text("SELECT 1;")

    files = list_transform_files(tmp_path)

    assert [path.name for path in files] == ["01_first.sql", "02_second.sql"]


def test_empty_folder_gives_no_files(tmp_path):
    assert list_transform_files(tmp_path) == []


def test_psql_meta_commands_are_removed():
    sql = "-- komentar\n\\set ON_ERROR_STOP on\n  \\echo halo\nSELECT 1;\n"

    cleaned = strip_psql_meta_commands(sql)

    assert "\\set" not in cleaned
    assert "\\echo" not in cleaned
    assert "-- komentar" in cleaned
    assert "SELECT 1;" in cleaned


def test_sql_file_runs_inside_one_transaction(tmp_path):
    path = tmp_path / "01_view.sql"
    path.write_text("\\set ON_ERROR_STOP on\nCREATE VIEW v AS SELECT 1;\n")
    conn = RecordingConnection()

    apply_sql_file(conn, path)

    assert conn.events[0] == "begin"
    assert "CREATE VIEW v AS SELECT 1;" in conn.events[1]
    assert "\\set" not in conn.events[1]
    assert conn.events[2] == "commit"
