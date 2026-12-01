"""Testing Command untuk CLI"""

from importlib.metadata import version

import pytest

from stock_pipeline.cli import main


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    """--version print version package yang terinstall dan keluar dengan code 0"""
    # Arrange
    expected_version = version("stock-pipeline")

    # Act
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])

    # Assert
    assert exc_info.value.code == 0
    output = capsys.readouterr().out
    assert "stock-pipeline" in output
    assert expected_version in output


def test_no_arguments_returns_zero() -> None:
    """Run tanpa argument command akan mengembalikan nilai 0"""
    # Act
    exit_code = main([])

    # Assert
    assert exit_code == 0
