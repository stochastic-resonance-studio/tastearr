import httpx


def fetch_html(url: str, flaresolverr_url: str, client: httpx.Client,
               max_timeout_ms: int = 60000) -> str:
    resp = client.post(
        f"{flaresolverr_url.rstrip('/')}/v1",
        json={"cmd": "request.get", "url": url, "maxTimeout": max_timeout_ms},
        timeout=max_timeout_ms / 1000 + 10,
    )
    resp.raise_for_status()
    return resp.json()["solution"]["response"]
