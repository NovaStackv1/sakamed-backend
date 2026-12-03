insert into storage.buckets (id, name, public)
values ('prescriptions', 'prescriptions', false),
       ('licenses', 'licenses', false)
on conflict (id) do nothing;