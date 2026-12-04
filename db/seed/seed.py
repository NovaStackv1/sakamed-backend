"""
Seed SakaMed demo data. Safe to run more than once.

Run from the backend folder:
    python ../db/seed/seed.py            # add demo data
    python ../db/seed/seed.py --reset    # remove demo data first, then add it again

Only touches accounts ending in @sakamed.test. Real pharmacies are never deleted.
"""

import argparse
import math
import os
import random
import sys
from pathlib import Path

import psycopg
from argon2 import PasswordHasher
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True))

# Allow running from repo root, db/seed/, or backend/.
BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from core.migrations import run_migrations  # noqa: E402

DEMO_DOMAIN = "sakamed.test"
PHARMACY_COUNT = 12  # 1-10 approved, 11 pending, 12 rejected
_hasher = PasswordHasher()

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


def ensure_user(
    conn: psycopg.Connection,
    email: str,
    full_name: str,
    password_hash: str,
    role: str = "patient",
) -> str:
    """Create the login and profile if it does not exist. Returns its id."""
    normalized = email.strip().lower()
    row = conn.execute(
        "SELECT id FROM public.users WHERE lower(email) = %s",
        (normalized,),
    ).fetchone()
    if row is None:
        user_id = conn.execute(
            """
            INSERT INTO public.users (email, password_hash)
            VALUES (%s, %s)
            RETURNING id
            """,
            (normalized, password_hash),
        ).fetchone()[0]
    else:
        user_id = row[0]

    conn.execute(
        """
        INSERT INTO public.profiles (id, role, full_name)
        VALUES (%s, %s, %s)
        ON CONFLICT (id) DO UPDATE SET role = EXCLUDED.role
        """,
        (user_id, role, full_name),
    )
    return str(user_id)


def reset_demo_data(conn: psycopg.Connection) -> None:
    demo_ids = "SELECT id FROM public.users WHERE lower(email) LIKE %s"
    like = f"%@{DEMO_DOMAIN}"
    conn.execute(
        f"DELETE FROM public.orders WHERE patient_id IN ({demo_ids}) "
        f"OR pharmacy_id IN (SELECT id FROM public.pharmacies WHERE owner_id IN ({demo_ids}))",
        (like, like),
    )
    conn.execute(f"DELETE FROM public.pharmacies WHERE owner_id IN ({demo_ids})", (like,))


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

    dsn = env("DATABASE_URL")
    run_migrations(dsn)

    password = env("SEED_DEMO_PASSWORD")
    password_hash = _hasher.hash(password)
    center_lat = float(os.getenv("SEED_CENTER_LAT", "0.05"))
    center_lng = float(os.getenv("SEED_CENTER_LNG", "37.65"))
    rng = random.Random(42)  # fixed seed: same demo data every run

    with psycopg.connect(dsn) as conn:
        if args.reset:
            reset_demo_data(conn)
            print("Removed demo orders, pharmacies and stock")

        ensure_user(conn, f"admin@{DEMO_DOMAIN}", "Demo Admin", password_hash, role="admin")
        ensure_user(conn, f"patient@{DEMO_DOMAIN}", "Demo Patient", password_hash, role="patient")

        base_prices = {}
        for generic, brands, strength, form, rx, price in MEDICINES:
            base_prices[(generic, strength, form)] = price
            conn.execute(
                "INSERT INTO public.medicines "
                "(generic_name, brand_names, strength, form, requires_prescription) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (generic, brands, strength, form, rx),
            )
        medicines = conn.execute(
            "SELECT id, generic_name, strength, form FROM public.medicines"
        ).fetchall()

        for i in range(1, PHARMACY_COUNT + 1):
            email = f"pharmacy{i:02d}@{DEMO_DOMAIN}"
            owner_id = ensure_user(
                conn,
                email,
                f"Pharmacy Owner {i:02d}",
                password_hash,
                role="pharmacy",
            )

            lat, lng = random_point(rng, center_lat, center_lng)
            review_status, reason = "approved", None
            if i == 11:
                review_status = "pending"
            if i == 12:
                review_status, reason = "rejected", "Licence number could not be verified"

            conn.execute(
                "INSERT INTO public.pharmacies "
                "(owner_id, name, ppb_license_no, phone, address, location, "
                "opening_hours, offers_delivery, delivery_fee, status, rejection_reason) "
                "VALUES (%s, %s, %s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, "
                "%s, %s, %s, %s, %s) ON CONFLICT (owner_id) DO NOTHING",
                (
                    owner_id,
                    f"Sample Pharmacy {i:02d}",
                    f"PPB-DEMO-{i:04d}",
                    f"+2547000000{i:02d}",
                    f"Sample address {i:02d} (demo data)",
                    lng,  # longitude first, then latitude
                    lat,
                    "Mon-Sat 8:00-20:00",
                    i % 4 != 0,
                    100 if i % 4 != 0 else 0,
                    review_status,
                    reason,
                ),
            )

            if review_status != "approved":
                continue
            pharmacy_id = conn.execute(
                "SELECT id FROM public.pharmacies WHERE owner_id = %s", (owner_id,)
            ).fetchone()[0]
            for medicine_id, generic, strength, form in medicines:
                if rng.random() > 0.75:  # each pharmacy stocks about 75% of the list
                    continue
                roll = rng.random()
                stock_status = "in_stock" if roll < 0.70 else "low" if roll < 0.85 else "out"
                base = base_prices.get((generic, strength, form), 100)
                price = max(5, round(base * rng.uniform(0.9, 1.25) / 5) * 5)
                hours_ago = rng.choice([1, 3, 6, 12, 24, 48, 72, 120])
                conn.execute(
                    "INSERT INTO public.inventory "
                    "(pharmacy_id, medicine_id, status, price, updated_at) "
                    "VALUES (%s, %s, %s, %s, now() - make_interval(hours => %s::int)) "
                    "ON CONFLICT (pharmacy_id, medicine_id) DO NOTHING",
                    (pharmacy_id, medicine_id, stock_status, price, hours_ago),
                )

    print(f"Seeded {len(MEDICINES)} medicines and {PHARMACY_COUNT} sample pharmacies")
    print(
        f"Logins: admin@{DEMO_DOMAIN}, patient@{DEMO_DOMAIN}, "
        f"pharmacy01@{DEMO_DOMAIN} ... pharmacy12@{DEMO_DOMAIN}"
    )
    print("Password: the value of SEED_DEMO_PASSWORD")


if __name__ == "__main__":
    main()
