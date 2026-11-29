"""Exercise a complete customer voice order and a real shared captain point."""


def test_voice_pillbox_checkout_and_captain_tracking(client):
    def turn(text, language="en-IN"):
        response = client.post("/api/voice/turn", json={
            "transcript": text, "elder_id": 1, "session_id": "hands-free-checkout", "language": language,
        })
        assert response.status_code == 200, response.text
        return response.json()

    stock = turn("How many medicines do I have?")
    assert stock["intent"] == "PILLBOX_CHECK"
    assert "tablets recorded" in stock["readback_text"]
    tamil = turn("எத்தனை மாத்திரை உள்ளது", "ta-IN")
    assert tamil["language"] == "ta-IN"
    assert tamil["intent"] == "PILLBOX_CHECK"
    assert "மாத்திரைகள்" in tamil["readback_text"]

    assert turn("I need Dolo 650")["order"]["status"] == "DRAFT"
    assert turn("Move forward")["ui_action"] == "SHOW_COMPARISON"
    assert turn("Send it")["ui_action"] == "TRIGGER_GPS"
    checkout = turn("Use my saved address")
    assert checkout["ui_action"] == "SHOW_ADDRESS_CONFIRM"
    assert "Say yes to place this order" in checkout["readback_text"]
    assert turn("Yes but wait")["order"]["status"] == "DRAFT"
    order = turn("Yes")["order"]
    assert order["status"] == "PLACED"

    prefix = f"/api/orders/{order['id']}"
    assert client.post(prefix + "/accept", json={}).status_code == 200
    assert client.post(prefix + "/dispatch", json={}).status_code == 200
    tracking = turn("Where is the captain?")
    assert tracking["ui_action"] == "SHOW_TRACKING"
    assert tracking["order"]["id"] == order["id"]
    assert "not available" in tracking["readback_text"]

    api_path = f"/api/tracking/orders/{order['id']}"
    link = client.post(api_path + "/captain-link", json={"pharmacy_id": order["pharmacy_id"]})
    assert link.status_code == 200, link.text
    point = {"token": link.json()["token"], "latitude": 21.14, "longitude": 79.08}
    assert client.post("/api/tracking/captain-position", json=point).status_code == 200
    assert "latest shared location" in turn("Show the captain on the map")["readback_text"]
    payload = {"session_id": "hands-free-checkout"}
    assert client.post(api_path + "/customer-position", json=payload).json()["position"]["latitude"] == 21.14
    assert client.post(prefix + "/deliver", json={}).status_code == 200
    assert client.post(api_path + "/customer-position", json=payload).json()["position"] is None
    assert client.post("/api/tracking/captain-position", json=point).status_code == 404
