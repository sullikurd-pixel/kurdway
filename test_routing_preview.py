
import asyncio,os
from routing_preview import route_request
def test_disabled_and_cross_origin(monkeypatch):
    async def run():
        async def receive():return {"type":"http.request","body":b"{}"}
        async def app(*a):raise AssertionError()
        for enabled,origin,status in [("0",b"",503),("1",b"https://example.org",403),("1",b"",422)]:
            monkeypatch.setenv("KURDWAY_BROUTER_ENABLED",enabled)
            out=[]
            async def send(m):out.append(m)
            scope={"type":"http","headers":[(b"origin",origin),(b"content-type",b"application/json")]}
            await route_request(app,scope,receive,send)
            assert out[0]["status"]==status
    asyncio.run(run())
