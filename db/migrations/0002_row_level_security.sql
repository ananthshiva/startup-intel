-- Supabase exposes public tables through its web API. Turn on row-level
-- security so the public (anon) key can only read, never write. Writes come
-- from our fetchers, which connect with the database password instead.

alter table companies          enable row level security;
alter table sources            enable row level security;
alter table claims             enable row level security;
alter table corrections        enable row level security;
alter table schema_migrations  enable row level security;

create policy "public read" on companies   for select using (true);
create policy "public read" on sources     for select using (true);
create policy "public read" on claims      for select using (true);
create policy "public read" on corrections for select using (true);  -- the correction log is public
