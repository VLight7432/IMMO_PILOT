alter table public.access_tokens
  add column if not exists expires_at timestamp with time zone;

update public.access_tokens
set expires_at = created_at + interval '1 hour'
where expires_at is null;

alter table public.access_tokens
  alter column expires_at set not null;

create index if not exists access_tokens_expires_at_idx
  on public.access_tokens (expires_at);