-- Supabase exposes tables over a public REST API using the anon key,
-- and that key ships inside the frontend. Turning RLS on with NO policies
-- means the browser cannot read or write any table directly.
-- Our backend connects with the database owner role, which bypasses RLS.
alter table public.profiles    enable row level security;
alter table public.pharmacies  enable row level security;
alter table public.medicines   enable row level security;
alter table public.inventory   enable row level security;
alter table public.orders      enable row level security;
alter table public.order_items enable row level security;