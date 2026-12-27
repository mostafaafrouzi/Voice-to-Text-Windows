import io
import json
from unittest.mock import patch

from app.core import updater
from app.core.network import proxy_opener


def test_update_check_uses_the_configured_proxy():
    body = io.BytesIO(json.dumps({"tag_name": "v999.0.0", "assets": []}).encode())
    with patch.object(updater.config, "get", return_value="http://127.0.0.1:10809"), \
         patch.object(updater, "proxy_opener") as opener:
        opener.return_value.open.return_value = body
        result = updater.check_for_updates()
    opener.assert_called_once_with("http://127.0.0.1:10809")
    assert result.has_update and result.latest_version == "v999.0.0"


def test_proxy_opener_routes_both_schemes():
    def proxies(opener):
        return next((h.proxies for h in opener.handlers if hasattr(h, "proxies")), None)

    address = "http://127.0.0.1:10809"
    assert proxies(proxy_opener(f" {address} ")) == {"http": address, "https": address}
