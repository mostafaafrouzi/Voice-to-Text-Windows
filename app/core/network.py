import urllib.request


def proxy_opener(proxy):
    """Build a URL opener for the configured proxy, or the system settings when it is empty."""
    proxy = proxy.strip()
    proxies = {"http": proxy, "https": proxy} if proxy else None
    return urllib.request.build_opener(urllib.request.ProxyHandler(proxies))
