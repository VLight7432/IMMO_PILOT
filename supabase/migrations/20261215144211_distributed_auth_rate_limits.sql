create table if not exists public.auth_rate_limit_buckets (
  key varchar(255) primary key,
  window_started_at timestamptz not null,
  attempts integer not null default 0
);

alter table public.auth_rate_limit_buckets enable row level security;
revoke all on table public.auth_rate_limit_buckets from anon, authenticated;