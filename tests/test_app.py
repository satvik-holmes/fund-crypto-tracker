"""
Smoke test for the whole Streamlit page, using Streamlit's built-in test
runner (AppTest). It runs app.py in Demo mode, so no internet is needed,
and checks the page renders without errors.
"""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def test_app_runs_in_demo_mode():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.sidebar.toggle[0].set_value(True).run()  # switch on Demo mode
    assert not at.exception
    assert at.title[0].value.startswith("📈")
    assert len(at.dataframe) >= 1  # overview table is there
    # The demo data always ends with a big move, so the alert box shows.
    assert any("Big moves" in e.value for e in at.error)
