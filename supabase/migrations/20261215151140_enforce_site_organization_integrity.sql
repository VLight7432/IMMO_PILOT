do $$
begin
  if exists (
    select 1
    from public.properties p
    join public.sites s on s.id = p.site_id
    where p.site_id is not null
      and p.organization_id is distinct from s.organization_id
  ) then
    raise exception 'properties.site_id contains cross-organization references';
  end if;

  if exists (
    select 1
    from public.memberships m
    join public.sites s on s.id = m.site_id
    where m.site_id is not null
      and m.organization_id is distinct from s.organization_id
  ) then
    raise exception 'memberships.site_id contains cross-organization references';
  end if;
end
$$;

create unique index if not exists sites_id_organization_uidx
  on public.sites (id, organization_id);

alter table public.properties
  add constraint fk_properties_site_organization
  foreign key (site_id, organization_id)
  references public.sites (id, organization_id);

alter table public.memberships
  add constraint fk_memberships_site_organization
  foreign key (site_id, organization_id)
  references public.sites (id, organization_id);