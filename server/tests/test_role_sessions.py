def test_role_and_resource_isolation(client):
    assert client.get("/api/orders").status_code == 401
    assert client.post("/api/session/login",json={"role":"USER","profile_id":1}).is_success
    assert client.get("/api/workspace/customer/1").is_success
    assert client.get("/api/workspace/customer/2").status_code == 403
    assert client.get("/api/workspace/pharmacy/1").status_code == 403
    assert client.get("/api/orders?pharmacy_id=1").status_code == 403
    assert client.post("/api/session/login",json={"role":"PHARMACY","profile_id":1}).status_code == 409
    reply = client.post("/api/voice/turn",json={"elder_id":1,"session_id":"role-session-check","language":"en-IN","transcript":"How many medicines do I have?"})
    assert reply.is_success
    assert client.get("/api/session/conversations").json()[0]["id"]=="role-session-check"
    assert client.get("/api/session/conversations/role-session-check").json()[0]["assistant"]
    assert client.post("/api/session/logout").is_success
    assert client.get("/api/session/conversations").status_code == 403
    assert client.post("/api/session/login",json={"role":"PHARMACY","profile_id":2}).is_success
    assert client.get("/api/workspace/pharmacy/2").is_success
    assert client.get("/api/workspace/pharmacy/1").status_code==403
    assert client.get("/api/workspace/customer/1").status_code==403
    assert client.post("/api/voice/turn",json={"elder_id":1,"transcript":"test"}).status_code==403
