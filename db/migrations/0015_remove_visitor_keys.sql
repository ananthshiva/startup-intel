-- Visitors no longer run AI with their own key: every AI step runs on the
-- project's own key in the fetchers. Remove the queue those results went
-- through. Anything that passed its checks already lives in claims or
-- job_analyses, and keeps its ":visitor-key" mark there.
--
-- The anon key is public, so the table would otherwise stay open to inserts
-- that nothing reads.

drop function if exists contribution_status(uuid);
drop table if exists ai_contributions;            -- also drops its rate-limit trigger
drop function if exists limit_ai_contributions();
alter table company_requests drop column if exists own_key;

-- prune_closed_jobs() no longer has AI results to delete.
drop function if exists prune_closed_jobs(integer);
create function prune_closed_jobs(keep_days integer default 30)
returns table (descriptions_cleared bigint, requests_deleted bigint)
language plpgsql security definer set search_path = public as $$
declare
  cleared bigint;
  deleted bigint;
begin
  update jobs set description_text = null
   where closed_at < now() - make_interval(days => keep_days)
     and description_text is not null;
  get diagnostics cleared = row_count;

  delete from company_requests
   where status <> 'pending' and processed_at < now() - interval '90 days';
  get diagnostics deleted = row_count;

  return query select cleared, deleted;
end
$$;
revoke all on function prune_closed_jobs(integer) from public, anon, authenticated;
