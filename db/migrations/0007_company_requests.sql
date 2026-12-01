-- Requests to add a company, made from the browser extension's "Add to
-- startup-intel" button. Anyone may file one; nobody can read the list (it
-- shows which jobs people are looking at). A request's status is readable
-- only by its id, through request_status(). The processor
-- (fetchers/process_requests.py) works through pending rows.

create table company_requests (
  id            uuid primary key,
  company_name  text not null check (char_length(btrim(company_name)) between 2 and 120),
  website       text check (char_length(website) <= 200),
  role_title    text check (char_length(role_title) <= 200),
  posting_url   text check (char_length(posting_url) <= 500),
  status        text not null default 'pending'
                check (status in ('pending', 'added', 'exists', 'no_website', 'failed')),
  company_slug  text,
  role_job_id   bigint,
  note          text,
  created_at    timestamptz not null default now(),
  processed_at  timestamptz
);
create index company_requests_pending on company_requests (created_at) where status = 'pending';

alter table company_requests enable row level security;
create policy "anyone can file a request" on company_requests for insert
  with check (status = 'pending' and company_slug is null and role_job_id is null and note is null and processed_at is null);
grant insert on company_requests to anon, authenticated;

create function request_status(request_id uuid)
returns table (company_name text, role_title text, status text, company_slug text, role_job_id bigint, note text,
               created_at timestamptz, processed_at timestamptz)
language sql stable security definer set search_path = public as $$
  select company_name, role_title, status, company_slug, role_job_id, note, created_at, processed_at
  from company_requests where id = request_id
$$;
revoke all on function request_status(uuid) from public;
grant execute on function request_status(uuid) to anon, authenticated;
