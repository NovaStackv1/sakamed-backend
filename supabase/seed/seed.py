"""
Seed SakaMed demo data. Safe to run more than once.

Run from the backend folder:
    python ../supabase/seed/seed.py            # add demo data
    python ../supabase/seed/seed.py --reset    # remove demo data first, then add it again

Only touches accounts ending in @sakamed.test. Real pharmacies are never deleted.
"""
import argparse
import math
import os
import random
import sys

import psycopg
from dotenv import find_dotenv, load_dotenv
from supabase import create_client

load_dotenv(find_dotenv(usecwd=True))

DEMO_DOMAIN = "sakamed.test"
PHARMACY_COUNT = 12  # 1-10 approved, 11 pending, 12 rejected

# generic name, brand names, strength, form, needs prescription, typical price (KES)
# Sample data for demos. Have a pharmacist review the prescription flags before real use.
MEDICINES = [
    ("Paracetamol", ["Panadol", "Calpol"], "500mg", "tablet", False, 20),
    ("Paracetamol", ["Calpol"], "120mg/5ml", "syrup", False, 150),
    ("Ibuprofen", ["Brufen"], "400mg", "tablet", False, 40),
    ("Ibuprofen", ["Brufen"], "100mg/5ml", "syrup", False, 220),
    ("Diclofenac", ["Voltaren"], "50mg", "tablet", False, 30),
    ("Aspirin", ["Disprin"], "300mg", "tablet", False, 15),
    ("Amoxicillin", ["Amoxil"], "500mg", "capsule", True, 25),
    ("Amoxicillin", ["Amoxil"], "250mg/5ml", "suspension", True, 250),
    ("Amoxicillin + Clavulanic acid", ["Augmentin"], "625mg", "tablet", True, 90),
    ("Azithromycin", ["Zithromax"], "500mg", "tablet", True, 200),
    ("Ciprofloxacin", ["Ciprobay"], "500mg", "tablet", True, 40),
    ("Metronidazole", ["Flagyl"], "400mg", "tablet", True, 10),
    ("Doxycycline", ["Vibramycin"], "100mg", "capsule", True, 15),
    ("Cefuroxime", ["Zinnat"], "500mg", "tablet", True, 150),
    ("Co-trimoxazole", ["Septrin"], "480mg", "tablet", True, 10),
    ("Artemether + Lumefantrine", ["Coartem"], "20mg/120mg", "tablet", True, 250),
    ("Fluconazole", ["Diflucan"], "150mg", "capsule", True, 150),
    ("Albendazole", ["Zentel"], "400mg", "tablet", False, 60),
    ("Metformin", ["Glucophage"], "500mg", "tablet", True, 10),
    ("Gliclazide", ["Diamicron"], "80mg", "tablet", True, 25),
    ("Amlodipine", ["Norvasc"], "5mg", "tablet", True, 15),
    ("Amlodipine", ["Norvasc"], "10mg", "tablet", True, 20),
    ("Losartan", ["Cozaar"], "50mg", "tablet", True, 30),
    ("Enalapril", ["Renitec"], "10mg", "tablet", True, 15),
    ("Atenolol", ["Tenormin"], "50mg", "tablet", True, 10),
    ("Hydrochlorothiazide", [], "25mg", "tablet", True, 10),
    ("Furosemide", ["Lasix"], "40mg", "tablet", True, 10),
    ("Atorvastatin", ["Lipitor"], "20mg", "tablet", True, 40),
    ("Simvastatin", ["Zocor"], "20mg", "tablet", True, 25),
    ("Salbutamol", ["Ventolin"], "100mcg", "inhaler", True, 450),
    ("Prednisolone", [], "5mg", "tablet", True, 8),
    ("Insulin (human)", ["Actrapid"], "100IU/ml", "vial", True, 900),
    ("Omeprazole", ["Losec"], "20mg", "capsule", False, 20),
    ("Hyoscine butylbromide", ["Buscopan"], "10mg", "tablet", False, 35),
    ("Cetirizine", ["Zyrtec"], "10mg", "tablet", False, 15),
    ("Chlorphenamine", ["Piriton"], "4mg", "tablet", False, 5),
    ("Loratadine", ["Claritin"], "10mg", "tablet", False, 20),
    ("Loperamide", ["Imodium"], "2mg", "capsule", False, 25),
    ("Oral rehydration salts", ["ORS"], "sachet", "powder", False, 30),
    ("Zinc sulphate", [], "20mg", "dispersible tablet", False, 15),
    ("Ferrous sulphate", [], "200mg", "tablet", False, 5),
    ("Folic acid", [], "5mg", "tablet", False, 5),
    ("Vitamin C", ["Redoxon"], "500mg", "tablet", False, 15),
    ("Dextromethorphan", [], "15mg/5ml", "syrup", False, 200),
    ("Levonorgestrel", ["Postinor-2"], "1.5mg", "tablet", False, 150),
    ("Miconazole", ["Daktarin"], "2%", "cream", False, 250),
    ("Hydrocortisone", [], "1%", "cream", False, 150),
    ("Povidone iodine", ["Betadine"], "10%", "solution", False, 150),
]


def env(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if not value:
        sys.exit(f"Missing environment variable: {name}")
    return value


def ensure_user(admin, conn, email: str, full_name: str, password: str) -> str:
    """Create the login if it does not exist. Returns its id."""
    find = "select id from auth.users where email = %s"
    row = conn.execute(find, (email,)).fetchone()
    if row is None:
        admin.auth.admin.create_user(
            {
                "email": email,
                "password": password,
                "email_confirm": True,
                "user_metadata": {"full_name": full_name},
            }
        )
        row = conn.execute(find, (email,)).fetchone()
    return str(row[0])


def reset_demo_data(conn) -> None:
    demo_ids = "select id from auth.users where email like %s"
    like = f"%@{DEMO_DOMAIN}"
    # orders reference profiles without cascade, so remove them first
    conn.execute(
        f"delete from orders where patient_id in ({demo_ids}) "
        f"or pharmacy_id in (select id from pharmacies where owner_id in ({demo_ids}))",
        (like, like),
    )
    # inventory is removed automatically with its pharmacy
    conn.execute(f"delete from pharmacies where owner_id in ({demo_ids})", (like,))


def random_point(rng: random.Random, lat: float, lng: float, radius_km: float = 4.0):
    distance = radius_km * math.sqrt(rng.random())
    angle = rng.uniform(0, 2 * math.pi)
    d_lat = distance * math.cos(angle) / 111.0
    d_lng = distance * math.sin(angle) / (111.0 * math.cos(math.radians(lat)))
    return lat + d_lat, lng + d_lng


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="remove demo data first")
    args = parser.parse_args()

    admin = create_client(env("SUPABASE_URL"), env("SUPABASE_SERVICE_ROLE_KEY"))
    password = env("SEED_DEMO_PASSWORD")
    # Example centre. Set SEED_CENTER_LAT / SEED_CENTER_LNG to the real Nchiru location.
    center_lat = float(os.getenv("SEED_CENTER_LAT", "0.05"))
    center_lng = float(os.getenv("SEED_CENTER_LNG", "37.65"))
    rng = random.Random(42)  # fixed seed: same demo data every run

    with psycopg.connect(env("DATABASE_URL"), prepare_threshold=None) as conn:
        if args.reset:
            reset_demo_data(conn)
            print("Removed demo orders, pharmacies and stock")

        # Accounts
        admin_id = ensure_user(admin, conn, f"admin@{DEMO_DOMAIN}", "Demo Admin", password)
        conn.execute("update profiles set role = 'admin' where id = %s", (admin_id,))
        ensure_user(admin, conn, f"patient@{DEMO_DOMAIN}", "Demo Patient", password)

        # Medicines
        base_prices = {}
        for generic, brands, strength, form, rx, price in MEDICINES:
            base_prices[(generic, strength, form)] = price
            conn.execute(
                "insert into medicines (generic_name, brand_names, strength, form, requires_prescription) "
                "values (%s, %s, %s, %s, %s) on conflict do nothing",
                (generic, brands, strength, form, rx),
            )
        medicines = conn.execute(
            "select id, generic_name, strength, form from medicines"
        ).fetchall()

        # Pharmacies and stock
        for i in range(1, PHARMACY_COUNT + 1):
            email = f"pharmacy{i:02d}@{DEMO_DOMAIN}"
            owner_id = ensure_user(admin, conn, email, f"Pharmacy Owner {i:02d}", password)
            conn.execute("update profiles set role = 'pharmacy' where id = %s", (owner_id,))

            lat, lng = random_point(rng, center_lat, center_lng)
            review_status, reason = "approved", None
            if i == 11:
                review_status = "pending"
            if i == 12:
                review_status, reason = "rejected", "Licence number could not be verified"

            conn.execute(
                "insert into pharmacies (owner_id, name, ppb_license_no, phone, address, location, "
                "opening_hours, offers_delivery, delivery_fee, status, rejection_reason) "
                "values (%s, %s, %s, %s, %s, st_setsrid(st_makepoint(%s, %s), 4326)::geography, "
                "%s, %s, %s, %s, %s) on conflict (owner_id) do nothing",
                (
                    owner_id,
                    f"Sample Pharmacy {i:02d}",
                    f"PPB-DEMO-{i:04d}",
                    f"+2547000000{i:02d}",
                    f"Sample address {i:02d} (demo data)",
                    lng,  # longitude first, then latitude
                    lat,
                    "Mon-Sat 8:00-20:00",
                    i % 4 != 0,  # most offer delivery
                    100 if i % 4 != 0 else 0,
                    review_status,
                    reason,
                ),
            )

            if review_status != "approved":
                continue
            pharmacy_id = conn.execute(
                "select id from pharmacies where owner_id = %s", (owner_id,)
            ).fetchone()[0]
            for medicine_id, generic, strength, form in medicines:
                if rng.random() > 0.75:  # each pharmacy stocks about 75% of the list
                    continue
                roll = rng.random()
                stock_status = "in_stock" if roll < 0.70 else "low" if roll < 0.85 else "out"
                base = base_prices.get((generic, strength, form), 100)
                price = max(5, round(base * rng.uniform(0.9, 1.25) / 5) * 5)
                hours_ago = rng.choice([1, 3, 6, 12, 24, 48, 72, 120])  # some stale on purpose
                conn.execute(
                    "insert into inventory (pharmacy_id, medicine_id, status, price, updated_at) "
                    "values (%s, %s, %s, %s, now() - make_interval(hours => %s::int)) "
                    "on conflict (pharmacy_id, medicine_id) do nothing",
                    (pharmacy_id, medicine_id, stock_status, price, hours_ago),
                )

    print(f"Seeded {len(MEDICINES)} medicines and {PHARMACY_COUNT} sample pharmacies")
    print(f"Logins: admin@{DEMO_DOMAIN}, patient@{DEMO_DOMAIN}, pharmacy01@{DEMO_DOMAIN} ... pharmacy12@{DEMO_DOMAIN}")
    print("Password: the value of SEED_DEMO_PASSWORD")


if __name__ == "__main__":
    main()