def test_pharmacy_users_only_see_their_own_pharmacy(client, temp_pharmacy_users):
    registered = []
    for index, user in enumerate(temp_pharmacy_users, start=1):
        response = client.post(
            "/api/v1/pharmacies",
            headers=user["headers"],
            json={
                "name": f"Pytest Pharmacy {index}",
                "ppb_license_no": f"PPB-TEST-{user['id'][:12]}",
                "phone": f"+25470000000{index}",
                "address": f"Test address {index}",
                "lat": 0.05,
                "lng": 37.65,
                "opening_hours": "Mon-Sat 8:00-20:00",
                "offers_delivery": False,
                "delivery_fee": 0,
            },
        )
        assert response.status_code == 201, response.text
        registered.append(response.json())

    for user, own_pharmacy in zip(temp_pharmacy_users, registered, strict=True):
        response = client.get("/api/v1/pharmacies/me", headers=user["headers"])

        assert response.status_code == 200, response.text
        assert response.json()["id"] == own_pharmacy["id"]
        assert response.json()["owner_id"] == user["id"]
