alter table public.documents
  add column if not exists storage_delete_status text not null default 'active',
  add column if not exists storage_delete_attempts integer not null default 0,
  add column if not exists storage_delete_error text,
  add column if not exists storage_deleted_at timestamptz;

update public.documents
set storage_delete_status = 'pending'
where deleted_at is not null
  and storage_delete_status = 'active';

create index if not exists documents_storage_cleanup_idx
  on public.documents (organization_id, storage_delete_status, deleted_at);