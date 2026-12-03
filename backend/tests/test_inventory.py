import pytest
from supabase import create_client

from core.config import settings


def test_inventory_is_scoped_to_each_pharmacy_owner(client, temp_pharmacy_users):
    admin = create_client(settings.supabase_url, settings.supabase_service_role_key)
    medicines = admin.table("medicines").select("id").limit(1).execute().data
    if not medicines:
        pytest.skip("Seed at least one medicine before running live inventory tests.")
    medicine_id = medicines[0]["id"]

    pharmacies = []
    for index, user in enumerate(temp_pharmacy_users, start=1):
        response = client.post(
            "/api/v1/pharmacies",
            headers=user["headers"],
            json={
                "name": f"Inventory Test Pharmacy {index}",
                "ppb_license_no": f"PPB-INV-{user['id'][:12]}",
                "phone": f"+25470100000{index}",
                "address": f"Inventory test address {index}",
                "lat": 0.05,
                "lng": 37.65,
                "opening_hours": "Mon-Sat 8:00-20:00",
                "offers_delivery": False,
                "delivery_fee": 0,
            },
        )
        assert response.status_code == 201, response.text
        pharmacies.append(response.json())

    for pharmacy in pharmacies:
        approval = (
            admin.table("pharmacies")
            .update({"status": "approved"})
            .eq("id", pharmacy["id"])
            .select("id, status")
            .execute()
        )
        assert approval.data and approval.data[0]["status"] == "approved"

    for index, user in enumerate(temp_pharmacy_users, start=1):
        response = client.put(
            f"/api/v1/inventory/{medicine_id}",
            headers=user["headers"],
            json={"status": "in_stock", "price": 350 + index},
        )
        assert response.status_code == 200, response.text
        assert response.json()["pharmacy_id"] == pharmacies[index - 1]["id"]

    for user, own_pharmacy in zip(temp_pharmacy_users, pharmacies, strict=True):
        response = client.get("/api/v1/inventory", headers=user["headers"])

        assert response.status_code == 200, response.text
        items = response.json()["items"]
        assert [item["pharmacy_id"] for item in items] == [own_pharmacy["id"]]
        assert items[0]["medicine_id"] == medicine_id

    update = client.put(
        f"/api/v1/inventory/{medicine_id}",
        headers=temp_pharmacy_users[1]["headers"],
        json={"status": "low", "price": 999},
    )
    assert update.status_code == 200, update.text
    assert update.json()["pharmacy_id"] == pharmacies[1]["id"]

    first_inventory = client.get(
        "/api/v1/inventory",
        headers=temp_pharmacy_users[0]["headers"],
    )
    second_inventory = client.get(
        "/api/v1/inventory",
        headers=temp_pharmacy_users[1]["headers"],
    )
    assert first_inventory.json()["items"][0]["price"] == 351
    assert second_inventory.json()["items"][0]["price"] == 999
