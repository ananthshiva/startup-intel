-- AI results made in a visitor's browser with the visitor's own Gemini key.
-- The key never reaches us: the browser calls Google directly and sends us only
-- the model's answer. Anyone may file one (insert only, size-capped); nobody can
-- read the queue. fetchers/accept_contributions.py checks each one against
-- source text it fetches itself, with stricter rules than for our own runs,
-- and only then writes claims or a job analysis. A result's status is readable
-- by its id, through contribution_status().

create table ai_contributions (
  id            uuid primary key,
  kind          text not null check (kind in ('profile', 'job_analysis')),
  company_slug  text check (char_length(company_slug) <= 120),
  job_id        bigint,
  model         text not null check (model ~ '^gemini-[a-z0-9.-]{1,60}$'),
  result        jsonb not null check (octet_length(result::text) <= 100000),
  status        text not null default 'pending'
                check (status in ('pending', 'accepted', 'rejected', 'skipped')),
  kept          integer,
  rejected      integer,
  note          text,
  created_at    timestamptz not null default now(),
  processed_at  timestamptz,
  check ((kind = 'profile' and company_slug is not null and job_id is null)
      or (kind = 'job_analysis' and job_id is not null and company_slug is null))
);
create index ai_contributions_pending on ai_contributions (created_at) where status = 'pending';

alter table ai_contributions enable row level security;
create policy "anyone can contribute" on ai_contributions for insert
  with check (status = 'pending' and kept is null and rejected is null and note is null and processed_at is null);
grant insert on ai_contributions to anon, authenticated;

create function contribution_status(contribution_id uuid)
returns table (kind text, company_slug text, job_id bigint, status text, kept integer, rejected integer, note text,
               created_at timestamptz, processed_at timestamptz)
language sql stable security definer set search_path = public as $$
  select kind, company_slug, job_id, status, kept, rejected, note, created_at, processed_at
  from ai_contributions where id = contribution_id
$$;
revoke all on function contribution_status(uuid) from public;
grant execute on function contribution_status(uuid) to anon, authenticated;

-- An "add this company" request from someone with their own key: we skip our
-- own AI profile, and their browser builds it from the request page.
alter table company_requests add column own_key boolean not null default false;
