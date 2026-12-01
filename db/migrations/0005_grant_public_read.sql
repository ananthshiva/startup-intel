-- Supabase's public (anon) role needs SELECT on tables created by SQL.
-- Row-level security policies from earlier migrations still limit it to reading.

grant usage on schema public to anon, authenticated;
grant select on companies, sources, claims, corrections, job_boards, jobs, news_items to anon, authenticated;
