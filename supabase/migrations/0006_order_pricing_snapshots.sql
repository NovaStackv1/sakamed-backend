alter table public.orders
  add column if not exists delivery_fee numeric(10, 2) not null default 0 check (delivery_fee >= 0);

alter table public.order_items
  add column if not exists price_at_order numeric(10, 2) not null default 0 check (price_at_order >= 0);

create unique index if not exists order_items_order_medicine_idx
  on public.order_items (order_id, medicine_id);
