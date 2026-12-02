-- Keep the database inside Supabase's free 500 MB.
--
-- 1. A closed job's posting text is the bulk of each jobs row and nobody can
--    apply any more. prune_closed_jobs() clears description_text for jobs
--    closed more than keep_days ago; the row, its title, links, dates and its
--    analysis stay, so old links and the job page keep working. If the role
--    reappears on the board, the next sync writes the text back.
--    fetchers/fetch_jobs.py calls it at the end of each daily run.
-- 2. Finished "add a company" requests are deleted after 90 days, and
--    processed AI contributions (up to 100 KB each) after 30 days: what passed
--    the checks already lives in claims or job_analyses.
-- 3. The anon key is public, so anyone can insert company requests and AI
--    contributions straight into Supabase, past the website's own limits.
--    Triggers cap each at 100 new rows an hour across everyone; more than
--    that is a flood, not readers.

create or replace function prune_closed_jobs(keep_days integer default 30)
returns table (descriptions_cleared bigint, requests_deleted bigint, contributions_deleted bigint)
language plpgsql security definer set search_path = public as $$
declare
  cleared bigint;
  deleted bigint;
  contribs bigint;
begin
  update jobs set description_text = null
   where closed_at < now() - make_interval(days => keep_days)
     and description_text is not null;
  get diagnostics cleared = row_count;

  delete from company_requests
   where status <> 'pending' and processed_at < now() - interval '90 days';
  get diagnostics deleted = row_count;

  delete from ai_contributions
   where status <> 'pending' and processed_at < now() - interval '30 days';
  get diagnostics contribs = row_count;

  return query select cleared, deleted, contribs;
end
$$;
revoke all on function prune_closed_jobs(integer) from public, anon, authenticated;

create index if not exists company_requests_created on company_requests (created_at);

create or replace function limit_company_requests()
returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if (select count(*) from company_requests where created_at > now() - interval '1 hour') >= 100 then
    raise exception 'Too many company requests in the last hour. Please try again later.'
      using errcode = 'P0001';
  end if;
  return new;
end
$$;

drop trigger if exists company_requests_rate_limit on company_requests;
create trigger company_requests_rate_limit
  before insert on company_requests
  for each row execute function limit_company_requests();

create index if not exists ai_contributions_created on ai_contributions (created_at);

create or replace function limit_ai_contributions()
returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if (select count(*) from ai_contributions where created_at > now() - interval '1 hour') >= 100 then
    raise exception 'Too many AI results in the last hour. Please try again later.'
      using errcode = 'P0001';
  end if;
  return new;
end
$$;

drop trigger if exists ai_contributions_rate_limit on ai_contributions;
create trigger ai_contributions_rate_limit
  before insert on ai_contributions
  for each row execute function limit_ai_contributions();
