alter table public.documents add column if not exists retention_until date;
alter table public.documents add column if not exists deleted_at timestamptz;
create index if not exists documents_retention_idx on public.documents (organization_id, retention_until)
where deleted_at is null;