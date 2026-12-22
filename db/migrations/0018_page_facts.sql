-- Company details read from a company's LinkedIn page by the browser
-- extension, waiting to be checked. Someone opens the page, clicks the
-- extension and presses Save; the website files the details here.
-- fetchers/process_page_facts.py checks each one belongs to the company it
-- names (the page's website must be the company's own domain, or the names
-- must match) and only then writes Reported claims citing the page.
--
-- Like company_requests: anyone may file one (insert only, size-capped),
-- nobody can read the queue, and a trigger caps new rows at 200 an hour
-- across everyone, since the anon key is public.

create table page_facts (
  id            uuid primary key,
  company_slug  text not null check (char_length(company_slug) between 1 and 120),
  source_url    text not null check (source_url ~ '^https://www\.linkedin\.com/company/[a-z0-9][a-z0-9_.-]{0,99}/$'),
  page_name     text check (char_length(page_name) <= 120),
  facts         jsonb not null check (jsonb_typeof(facts) = 'object' and octet_length(facts::text) <= 8000),
  status        text not null default 'pending' check (status in ('pending', 'accepted', 'rejected')),
  kept          integer,
  note          text,
  created_at    timestamptz not null default now(),
  processed_at  timestamptz
);
create index page_facts_pending on page_facts (created_at) where status = 'pending';
create index page_facts_created on page_facts (created_at);

alter table page_facts enable row level security;
create policy "anyone can file page facts" on page_facts for insert
  with check (status = 'pending' and kept is null and note is null and processed_at is null);
grant insert on page_facts to anon, authenticated;

create function limit_page_facts()
returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if (select count(*) from page_facts where created_at > now() - interval '1 hour') >= 200 then
    raise exception 'Too many saved pages in the last hour. Please try again later.'
      using errcode = 'P0001';
  end if;
  return new;
end
$$;

create trigger page_facts_rate_limit
  before insert on page_facts
  for each row execute function limit_page_facts();
