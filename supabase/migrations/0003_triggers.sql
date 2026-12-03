-- 1. Create a profile for every new login. Role is ALWAYS 'patient' here.
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.profiles (id, role, full_name)
  values (
    new.id,
    'patient',
    coalesce(new.raw_user_meta_data ->> 'full_name', new.raw_user_meta_data ->> 'name')
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- Backfill anyone who signed up before this trigger existed
insert into public.profiles (id)
select id from auth.users
on conflict (id) do nothing;

-- 2. The database stamps "last updated", so no one can forget to do it in code
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

create trigger inventory_set_updated_at before update on public.inventory
  for each row execute function public.set_updated_at();
create trigger pharmacies_set_updated_at before update on public.pharmacies
  for each row execute function public.set_updated_at();
create trigger orders_set_updated_at before update on public.orders
  for each row execute function public.set_updated_at();