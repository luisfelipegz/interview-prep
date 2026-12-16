from streamlit.testing.v1 import AppTest


def visit(app: AppTest, target: str) -> None:
    """Follow the visible navigation controls in Streamlit tests."""
    def press(name: str) -> None:
        next(b for b in app.button if b.label == name).click().run()

    if target in ("Taxonomy", "Data"):
        press("Settings")
        if target == "Taxonomy":
            app.segmented_control[0].set_value(target).run()
        return
    area = {"Dashboard": "Home", "Study": "Progress", "Analytics": "Progress",
            "Interviews": "Practice"}.get(target, "Question Bank")
    app.sidebar.radio[0].set_value(area).run()
    if area == "Question Bank" and any(b.label == "Back to Question Bank" for b in app.button):
        press("Back to Question Bank")
    if target == "Study":
        app.segmented_control[0].set_value(target).run()
    elif target == "Interviews":
        press("Mock interviews & preparation")
    elif target in ("Add question", "Bulk import", "Historical recovery"):
        press(target)
