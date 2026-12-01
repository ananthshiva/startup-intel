-- Application intelligence: what each job posting asks for, extracted from
-- the posting text. Every skill and requirement carries a quote from the
-- posting; anything the quote check rejects is dropped.

create table job_analyses (
  job_id            bigint primary key references jobs(id) on delete cascade,
  description_hash  text not null,          -- re-analyse when the posting changes
  skills            jsonb not null,         -- [{name, importance: required|preferred, category, quote}]
  experience        jsonb,                  -- {text, quote} or null when the posting doesn't say
  responsibilities  jsonb not null,         -- [{text, quote}]
  rejected          integer not null default 0,
  model             text not null,
  analysed_at       timestamptz not null default now()
);

alter table job_analyses enable row level security;
create policy "public read" on job_analyses for select using (true);
grant select on job_analyses to anon, authenticated;
