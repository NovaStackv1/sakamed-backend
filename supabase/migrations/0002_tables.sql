-- One profile per login. Role lives HERE, never in the browser.
create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  role text not null default 'patient' check (role in ('patient', 'pharmacy', 'admin')),
  full_name text,
  phone text,                       -- optional: Google sign-in gives no phone
  default_delivery_address text,
  consent_accepted_at timestamptz,
  created_at timestamptz not null default now()
);

create table public.pharmacies (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null unique references public.profiles(id) on delete cascade,
  name text not null,
  ppb_license_no text not null unique,
  phone text not null,
  address text not null,
  location geography(Point, 4326) not null,
  opening_hours text,
  offers_delivery boolean not null default false,
  delivery_fee numeric(10, 2) not null default 0 check (delivery_fee >= 0),
  status text not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
  rejection_reason text,
  reviewed_by uuid references public.profiles(id),
  reviewed_at timestamptz,
  license_document_url text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index pharmacies_location_gix on public.pharmacies using gist (location);
create index pharmacies_status_idx on public.pharmacies (status);

create table public.medicines (
  id uuid primary key default gen_random_uuid(),
  generic_name text not null,
  brand_names text[] not null default '{}',
  strength text,
  form text,
  requires_prescription boolean not null default false,
  created_at timestamptz not null default now()
);
create unique index medicines_identity_idx
  on public.medicines (lower(generic_name), coalesce(strength, ''), coalesce(form, ''));
create index medicines_name_trgm_idx
  on public.medicines using gin (generic_name extensions.gin_trgm_ops);

create table public.inventory (
  id uuid primary key default gen_random_uuid(),
  pharmacy_id uuid not null references public.pharmacies(id) on delete cascade,
  medicine_id uuid not null references public.medicines(id) on delete cascade,
  status text not null default 'in_stock' check (status in ('in_stock', 'low', 'out')),
  price numeric(10, 2) check (price is null or price >= 0),
  updated_at timestamptz not null default now(),
  unique (pharmacy_id, medicine_id)
);
create index inventory_medicine_idx on public.inventory (medicine_id, status);

create table public.orders (
  id uuid primary key default gen_random_uuid(),
  patient_id uuid not null references public.profiles(id),
  pharmacy_id uuid not null references public.pharmacies(id),
  status text not null default 'requested' check (
    status in ('requested', 'accepted', 'out_for_delivery', 'delivered', 'rejected', 'cancelled')
  ),
  delivery_address text not null,
  delivery_location geography(Point, 4326),
  patient_phone text not null,
  prescription_image_url text,
  notes text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index orders_patient_idx on public.orders (patient_id, created_at desc);
create index orders_pharmacy_idx on public.orders (pharmacy_id, status, created_at desc);

create table public.order_items (
  id uuid primary key default gen_random_uuid(),
  order_id uuid not null references public.orders(id) on delete cascade,
  medicine_id uuid not null references public.medicines(id),
  quantity integer not null check (quantity > 0)
);
create index order_items_order_idx on public.order_items (order_id);