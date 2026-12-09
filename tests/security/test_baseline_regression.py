import asyncio
import httpx
import src.api as api_module


def _request(method: str, path: str, **kwargs) -> httpx.Response:
    async def _do():
        transport = httpx.ASGITransport(app=api_module.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(_do())


def test_simulation_mode_enforced():
    assert api_module.SIMULATION_MODE is True
    assert api_module.get_arduino_connection(1) is None
    assert api_module.get_arduino_connection(3) is None


def test_health_endpoint():
    resp = _request("GET", "/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("status") == "healthy"
    assert "classes" in data


def test_songs_catalog_available():
    resp = _request("GET", "/api/songs")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)


def test_arduino_status_in_simulation_mode():
    resp = _request("GET", "/api/arduino/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["angklung1"]["status"] == "simulation"
    assert data["angklung2"]["status"] == "simulation"
    assert data["angklung3"]["status"] == "simulation"


def test_play_note_and_stop_song_in_simulation_mode():
    play_resp = _request("GET", "/api/arduino/play", params={"note": 1, "angklung_id": 1})
    assert play_resp.status_code == 200
    pdata = play_resp.json()
    assert pdata["mode"] == "simulation"
    assert pdata["hardware_dispatched"] is False

    stop_resp = _request("GET", "/api/arduino/stop_song")
    assert stop_resp.status_code == 200


def test_midi_status_baseline():
    resp = _request("GET", "/api/midi/status")
    assert resp.status_code == 200
    data = resp.json()
    assert "active" in data
