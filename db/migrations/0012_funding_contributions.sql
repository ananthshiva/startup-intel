-- Visitors' own Gemini keys can also read a company's funding headlines.
-- Replace the checks on kind and target (dropped by definition, not by name).
do $$
declare c record;
begin
  for c in select conname from pg_constraint
           where conrelid = 'ai_contributions'::regclass and contype = 'c'
             and pg_get_constraintdef(oid) like '%kind%'
  loop
    execute format('alter table ai_contributions drop constraint %I', c.conname);
  end loop;
end $$;
alter table ai_contributions add constraint ai_contributions_kind_check
  check (kind in ('profile', 'job_analysis', 'funding'));
alter table ai_contributions add constraint ai_contributions_target_check
  check ((kind in ('profile', 'funding') and company_slug is not null and job_id is null)
      or (kind = 'job_analysis' and job_id is not null and company_slug is null));
