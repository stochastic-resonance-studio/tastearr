import httpx
import respx

from tastearr.clients.flaresolverr import fetch_html


@respx.mock
def test_fetch_html_returns_solution_response():
    respx.post("http://fs:8191/v1").mock(
        return_value=httpx.Response(200, json={"solution": {"response": "<html>hi</html>"}})
    )
    with httpx.Client() as c:
        html = fetch_html("https://x/y", "http://fs:8191", c)
    assert html == "<html>hi</html>"
