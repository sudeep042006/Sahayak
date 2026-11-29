def test_routine_approval_stock_and_receipt(client):
    def post(path, body):
        r = client.post("/api/" + path, json=body)
        assert r.is_success, r.text
        return r.json()

    customer = "workspace/customer/1/"
    post(customer + "medicines", {"code":"MED-001","action":"Add","quantity":2,"approved":True})
    post(customer + "routines", {"code":"MED-001","at":"20:30","quantity":1})
    def turn(text):
        return post("voice/turn", {"elder_id":1,"session_id":"workspace-actions","language":"en-IN","transcript":text})
    assert turn("I took 2 tablets of Telma 40")["intent"] == "REQUEST_APPROVAL"
    assert turn("Yes")["intent"] == "BOX_UPDATED"
    meds = client.get("/api/users/elders/1/usual-medicines").json()
    assert next(m["remaining_tablets"] for m in meds if m["medicine_code"]=="MED-001") == 4
    assert "20:30" in turn("my routine")["readback_text"]
    post(customer+"notes", {"kind":"Health history","description":"Demo checkup"})
    pharmacy = "workspace/pharmacy/1/"
    post(pharmacy+"stock", {"code":"MED-004","packs":5,"price":30})
    post(pharmacy+"purchases", {"code":"MED-004","packs":7,"supplier":"Demo wholesaler","auto_approve":True})
    snapshot = client.get("/api/"+pharmacy.rstrip("/")).json()
    post(pharmacy+"purchases/"+str(snapshot["purchases"][0]["id"])+"/advance?expected=Approved", {})
    stock = client.get("/api/"+pharmacy.rstrip("/")).json()["stock"]
    assert next(x["packs"] for x in stock if x["code"]=="MED-004") == 12
    assert len(stock) == 500
    o = next(x for x in client.get("/api/orders").json() if x["order_number"]=="SAH-DEMO-OTC-101")
    for step in ["accept","dispatch","deliver"]:
        post(f"orders/{o['id']}/{step}", {})
    post(pharmacy+"payments/"+str(o["id"]), {})
    assert client.get("/api/"+customer.rstrip("/")).json()["receipts"][0]["amount"] == o["total_amount_inr"]
