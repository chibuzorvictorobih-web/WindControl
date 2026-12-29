from streamlit.testing.v1 import AppTest


def test_app_and_form():
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not app.exception
    assert app.title[0].value == "WindControl"
    assert len(app.metric) == 4
    assert app.button[0].label == "Run simulation"
    assert app.button[1].label == "Apply settings & run"
    app.selectbox[0].select("Gust")
    app.button[0].click().run()
    assert not app.exception
    assert app.metric[2].value == "N/A"
    app.selectbox[0].select("Step")
    app.button[1].click().run()
    assert not app.exception
    assert app.metric[2].value == "10.50 s"
    app.selectbox[0].select("Gust")
    app.button[0].click().run()
    assert app.metric[2].value == "N/A"
    app.selectbox[0].select("Step")
    app.number_input[2].set_value(40)
    app.number_input[3].set_value(50)
    app.button[0].click().run()
    assert not app.exception
    assert len(app.error) == 1
    assert app.metric[2].value == "N/A"
