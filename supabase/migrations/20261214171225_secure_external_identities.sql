alter table public.users
  add column if not exists external_provider varchar(40),
  add column if not exists external_subject varchar(255);

create unique index if not exists users_external_identity_idx
  on public.users (external_provider, external_subject)
  where external_provider is not null and external_subject is not null;