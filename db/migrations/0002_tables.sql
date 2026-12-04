create table if not exists public.users (
  id uuid primary key default gen_random_uuid(),
  email text not null,
  password_hash text not null,
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create unique index if not exists users_email_lower_uidx on public.users (lower(email));

create table if not exists public.refresh_tokens (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users(id) on delete cascade,
  family_id uuid not null,
  token_hash text not null unique,
  expires_at timestamptz not null,
  revoked_at timestamptz,
  replaced_by uuid references public.refresh_tokens(id),
  created_at timestamptz not null default now()
);
create index if not exists refresh_tokens_user_idx on public.refresh_tokens (user_id);
create index if not exists refresh_tokens_family_idx on public.refresh_tokens (family_id);

-- One profile per login. Role lives here, never controlled by client tokens.
create table if not exists public.profiles (
  id uuid primary key references public.users(id) on delete cascade,
  role text not null default 'patient' check (role in ('patient', 'pharmacy', 'admin')),
  full_name text,
  phone text,
  default_delivery_address text,
  consent_accepted_at timestamptz,
  created_at timestamptz not null default now()
);

create table if not exists public.pharmacies (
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
create index if not exists pharmacies_location_gix on public.pharmacies using gist (location);
create index if not exists pharmacies_status_idx on public.pharmacies (status);

create table if not exists public.medicines (
  id uuid primary key default gen_random_uuid(),
  generic_name text not null,
  brand_names text[] not null default '{}',
  strength text,
  form text,
  requires_prescription boolean not null default false,
  created_at timestamptz not null default now()
);
create unique index if not exists medicines_identity_idx
  on public.medicines (lower(generic_name), coalesce(strength, ''), coalesce(form, ''));
create index if not exists medicines_name_trgm_idx
  on public.medicines using gin (generic_name gin_trgm_ops);

create table if not exists public.inventory (
  id uuid primary key default gen_random_uuid(),
  pharmacy_id uuid not null references public.pharmacies(id) on delete cascade,
  medicine_id uuid not null references public.medicines(id) on delete cascade,
  status text not null default 'in_stock' check (status in ('in_stock', 'low', 'out')),
  price numeric(10, 2) check (price is null or price >= 0),
  updated_at timestamptz not null default now(),
  unique (pharmacy_id, medicine_id)
);
create index if not exists inventory_medicine_idx on public.inventory (medicine_id, status);

create table if not exists public.orders (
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
  delivery_fee numeric(10, 2) not null default 0 check (delivery_fee >= 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists orders_patient_idx on public.orders (patient_id, created_at desc);
create index if not exists orders_pharmacy_idx on public.orders (pharmacy_id, status, created_at desc);

create table if not exists public.order_items (
  id uuid primary key default gen_random_uuid(),
  order_id uuid not null references public.orders(id) on delete cascade,
  medicine_id uuid not null references public.medicines(id),
  quantity integer not null check (quantity > 0),
  price_at_order numeric(10, 2) not null default 0 check (price_at_order >= 0)
);
create index if not exists order_items_order_idx on public.order_items (order_id);
create unique index if not exists order_items_order_medicine_idx
  on public.order_items (order_id, medicine_id);
