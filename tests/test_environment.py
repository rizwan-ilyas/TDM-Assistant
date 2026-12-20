from pathlib import Path


def test_streamlit_import():

    import streamlit

    assert streamlit.__version__


def test_pandas_import():

    import pandas

    assert pandas.__version__


def test_main_application_exists():

    app_file = Path("app.py")

    assert app_file.exists()