-- Job boards and open jobs. Jobs come straight from each company's public
-- ATS board, so they are Verified (as posted) and link to the original page.

create table job_boards (
  id          bigint generated always as identity primary key,
  company_id  bigint not null references companies(id) on delete cascade,
  ats         text not null check (ats in ('greenhouse', 'lever', 'ashby')),
  board       text not null,
  unique (ats, board)
);

create table jobs (
  id                bigint generated always as identity primary key,
  company_id        bigint not null references companies(id) on delete cascade,
  board_id          bigint not null references job_boards(id) on delete cascade,
  external_id       text not null,             -- the ATS's own job id
  title             text not null,
  location          text,
  department        text,
  employment_type   text,
  description_text  text,                      -- plain text of the posting, as posted
  compensation      text,                      -- only when the ATS publishes it
  posting_url       text not null,             -- the original posting
  apply_url         text not null,             -- where to apply
  source_id         bigint not null references sources(id),
  first_seen_at     timestamptz not null default now(),
  last_seen_at      timestamptz not null default now(),
  closed_at         timestamptz,               -- set when the job leaves the board
  unique (board_id, external_id)
);

create index jobs_open_by_company on jobs(company_id) where closed_at is null;

alter table job_boards enable row level security;
alter table jobs       enable row level security;
create policy "public read" on job_boards for select using (true);
create policy "public read" on jobs       for select using (true);
