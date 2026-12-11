from PySide6.QtCore import Qt, QUrl, QUrlQuery
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton
from PySide6.QtGui import QDesktopServices
from ..i18n import language, tr, direction
from ..version import __version__, __github_url__


def website_url(site):
    lang = language()
    domain = {"developer": "afrouzi.ir", "agency": "marunagency.com"}[site]
    url = QUrl("https://" + domain + ("/" if lang == "fa" else "/en/"))
    query = QUrlQuery()
    for key, value in {"source": "voice_to_text_windows", "medium": "desktop_app",
                       "campaign": "about", "content": f"{site}_{lang}"}.items():
        query.addQueryItem("utm_" + key, value)
    url.setQuery(query)
    return url


def show_about(parent=None):
    dialog = QDialog(parent)
    dialog.setWindowTitle(tr("About"))
    dialog.setLayoutDirection(direction())
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(f"Voice-to-Text Windows   v{__version__}"))
    layout.addWidget(QLabel(tr("Developed by Mostafa Afrouzi")))
    for title, url in [(tr("Developer website"), website_url("developer")),
                       (tr("Marun Agency"), website_url("agency")),
                       (tr("Report an issue"), QUrl(__github_url__ + "/issues"))]:
        btn = QPushButton(title)
        btn.clicked.connect(lambda checked=False, target=url: QDesktopServices.openUrl(target))
        layout.addWidget(btn)
    dialog.exec()
