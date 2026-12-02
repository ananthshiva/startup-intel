-- When each fetcher last looked at each company, found or not. With ~1,000
-- tracked startups, the slower fetchers (website briefs, Wikidata, funding)
-- work through the companies that are due first, within a time budget, so
-- every company gets a brief over a few days instead of one run timing out.
-- Internal bookkeeping: row-level security on, no public policy.

create table refresh_log (
  company_id  bigint not null references companies(id) on delete cascade,
  task        text not null,                    -- 'profile', 'wikidata', 'funding', 'news'
  checked_at  timestamptz not null default now(),
  outcome     text,                             -- 'ok', 'no pages', 'failed: ...'
  primary key (company_id, task)
);

alter table refresh_log enable row level security;
