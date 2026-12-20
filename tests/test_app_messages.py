"""Run the real Streamlit page headlessly and check what users see."""

import pytest
from streamlit.testing.v1 import AppTest

LEAK_WORDS = ("API key", "api key", "GROQ_API_KEY", "secrets.toml", "secrets")


def run_assessment(monkeypatch, developer_mode):
    monkeypatch.setenv("TDM_DEVELOPER_MODE", "1" if developer_mode else "0")

    app = AppTest.from_file("../app.py", default_timeout=30)
    app.secrets["GROQ_API_KEY"] = ""  # AI not configured in this setup.
    app.run()

    app.sidebar.radio[0].set_value("Patient Assessment").run()
    app.text_input(key="patient_id").input("DEMO-001")
    app.text_input(key="dose_value").input("0.125")
    app.text_input(key="concentration").input("0.7")
    app.button(key="submit_assessment").click().run()

    assert not app.exception
    return app


def visible_text(app):
    parts = [element.value for element in app.markdown]
    parts += [element.value for element in app.info]
    parts += [element.value for element in app.warning]
    parts += [element.value for element in app.error]
    parts += [element.value for element in app.caption]
    return "\n".join(str(part) for part in parts)


def test_users_never_see_api_key_details(monkeypatch):
    app = run_assessment(monkeypatch, developer_mode=False)
    text = visible_text(app)

    assert "AI interpretation is not available in this setup." in text
    assert not any(word in text for word in LEAK_WORDS)
    assert not [e for e in app.expander if e.label == "Developer details"]


def test_developer_mode_shows_the_technical_detail(monkeypatch):
    app = run_assessment(monkeypatch, developer_mode=True)

    details = [e for e in app.expander if e.label == "Developer details"]
    assert details
    assert "GROQ_API_KEY" in details[0].code[0].value


@pytest.mark.parametrize("api_key", ["", "test-key"])
def test_lab_report_chooser_accepts_pdf_only(monkeypatch, api_key):
    monkeypatch.setenv("TDM_DEVELOPER_MODE", "0")

    app = AppTest.from_file("../app.py", default_timeout=30)
    app.secrets["GROQ_API_KEY"] = api_key
    app.run()
    app.sidebar.radio[0].set_value("Patient Assessment").run()

    uploaders = app.get("file_uploader")
    assert len(uploaders) == 1
    assert list(uploaders[0].proto.type) == [".pdf"]
    assert "PDF only" in uploaders[0].proto.label
