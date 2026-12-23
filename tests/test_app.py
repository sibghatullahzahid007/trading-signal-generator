from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).parent.parent / "app.py")


def test_dashboard_runs_and_reacts():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception and not at.error
    labels = [m.label for m in at.metric]
    assert {"Signal", "Entry", "Stop loss", "Take profit", "Profit factor"} <= set(labels)
    at.sidebar.selectbox[2].set_value("1D").run()
    assert not at.exception and not at.error


def test_dashboard_waits_for_csv():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.sidebar.selectbox[0].set_value("CSV file").run()
    assert not at.exception and "Upload" in at.info[0].value
