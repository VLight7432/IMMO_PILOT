alter table public.maintenance_work_orders
    add column if not exists assigned_user_id integer references public.users(id) on delete set null;

create index if not exists ix_maintenance_work_orders_assigned_user_id
    on public.maintenance_work_orders (assigned_user_id);