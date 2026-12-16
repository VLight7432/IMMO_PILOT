create table if not exists public.stripe_webhook_events (
    event_id text primary key,
    event_type text not null,
    organization_id bigint references public.organizations(id) on delete set null,
    processed_at timestamptz not null default now()
);

create index if not exists ix_stripe_webhook_events_event_type
    on public.stripe_webhook_events (event_type);

create index if not exists ix_stripe_webhook_events_organization_id
    on public.stripe_webhook_events (organization_id);

alter table public.stripe_webhook_events enable row level security;