from app.i18n import tr
"""
ماژول بررسی بروزرسانی خودکار — استاندارد برنامه‌های جهانی.
در پس‌زمینه هنگام اجرا بررسی می‌کند، و امکان بررسی دستی از تنظیمات نیز دارد.
"""
import json
import threading
import urllib.error
import urllib.request
from packaging.version import Version
from app.config import config
from app.core.network import proxy_opener
from app.version import __version__, __releases_api__, __github_url__, __app_name__


class UpdateResult:
    def __init__(self, has_update: bool, latest_version: str = "", download_url: str = "",
                 release_notes: str = "", error: str = ""):
        self.has_update = has_update
        self.latest_version = latest_version
        self.download_url = download_url
        self.release_notes = release_notes
        self.error = error


def check_for_updates(timeout: int = 8) -> UpdateResult:
    """
    بررسی آخرین نسخه از GitHub Releases API.
    """
    try:
        req = urllib.request.Request(
            __releases_api__,
            headers={
                "User-Agent": f"{__app_name__}/v{__version__}",
                "Accept": "application/vnd.github.v3+json"
            }
        )
        with proxy_opener(config.get("proxy")).open(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        tag = data.get("tag_name", "").lstrip("v")
        if not tag:
            return UpdateResult(False, error=tr('Invalid version in the server response.'))

        latest = Version(tag)
        current = Version(__version__)

        # پیدا کردن لینک دانلود فایل EXE از assets
        download_url = ""
        assets = data.get("assets", [])
        for asset in assets:
            name = asset.get("name", "").lower()
            if name.endswith(".exe") and "setup" in name:
                download_url = asset["browser_download_url"]
                break
        # اگر installer نبود، EXE اصلی را انتخاب کن
        if not download_url:
            for asset in assets:
                name = asset.get("name", "").lower()
                if name.endswith(".exe"):
                    download_url = asset["browser_download_url"]
                    break

        release_notes = data.get("body", "").strip()

        if latest > current:
            return UpdateResult(
                has_update=True,
                latest_version=f"v{tag}",
                download_url=download_url,
                release_notes=release_notes
            )
        else:
            return UpdateResult(has_update=False, latest_version=f"v{tag}")

    except urllib.error.HTTPError as e:
        if e.code == 404:
            return UpdateResult(False, error=tr('No releases available.'))
        return UpdateResult(False, error=tr('HTTP error {}').format(e.code))

    except urllib.error.URLError:
        return UpdateResult(False, error=tr('Unable to connect for updates.'))

    except Exception as e:
        return UpdateResult(False, error=tr('Unexpected error: {}').format(e))


def check_updates_background(on_update_available=None, delay_seconds: float = 5.0):
    """
    بررسی بروزرسانی در پس‌زمینه چند ثانیه پس از راه‌اندازی برنامه.
    """
    def _delayed():
        import time
        time.sleep(delay_seconds)
        result = check_for_updates()
        if result.has_update and on_update_available:
            try:
                on_update_available(result)
            except Exception as e:
                print(f"[Updater] callback error: {e}")

    t = threading.Thread(target=_delayed, daemon=True)
    t.start()
    return t
