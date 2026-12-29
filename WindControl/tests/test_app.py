from streamlit.testing.v1 import AppTest


def test_app_and_form():
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not app.exception
    assert app.title[0].value == "WindControl"
    assert len(app.metric) == 4
    app.selectbox[0].select("Gust")
    app.button[0].click().run()
    assert not app.exception
    assert app.metric[2].value == "Not applicable"
    app.selectbox[0].select("Step")
    app.number_input[2].set_value(40)
    app.number_input[3].set_value(50)
    app.button[0].click().run()
    assert not app.exception
    assert len(app.error) == 1
    assert app.metric[2].value == "Not applicable"
