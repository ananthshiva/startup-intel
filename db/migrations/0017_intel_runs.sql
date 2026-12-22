-- One row per full intel run on a company (fetchers/gather.py): every source in
-- order, what each one did, and how complete the brief is afterwards. The site
-- reads the latest run to show whether a brief is complete; the gatherer reads
-- it to decide what to gather next.

create table intel_runs (
  id           bigint generated always as identity primary key,
  company_id   bigint not null references companies(id) on delete cascade,
  reason       text not null,                     -- 'requested', 'new', 'refresh', 'manual'
  started_at   timestamptz not null default now(),
  finished_at  timestamptz,
  steps        jsonb not null default '[]',       -- [{"step": "articles", "ok": true, "seconds": 12.3, "error": null}]
  coverage     jsonb,                             -- {"founders": "verified", "team_size": null, ...}
  score        real,                              -- share of coverage items found, 0 to 1
  complete     boolean not null default false     -- every step ran (false when the AI quota ran out partway)
);
create index intel_runs_latest on intel_runs (company_id, started_at desc);

alter table intel_runs enable row level security;
create policy "public read" on intel_runs for select using (true);
grant select on intel_runs to anon, authenticated;
