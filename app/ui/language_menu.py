from ..config import config
from ..languages import SPEECH_LANGUAGES
from ..i18n import tr


def populate_languages(menu, select):
    menu.clear()
    current = config.get("language")
    def add(parent, code):
        action = parent.addAction(SPEECH_LANGUAGES[code])
        action.setCheckable(True)
        action.setChecked(code == current)
        action.triggered.connect(lambda checked=False: select(code))
    for code in config.get("favorites"):
        add(menu, code)
    other = menu.addMenu(tr("All languages"))
    for code in SPEECH_LANGUAGES:
        add(other, code)
