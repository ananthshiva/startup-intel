-- Core trust model: every fact shown to users is a claim with a source,
-- a date, a label and a quote of the source text.

create type claim_label as enum ('verified', 'reported', 'estimate', 'unavailable');

create table companies (
  id            bigint generated always as identity primary key,
  slug          text not null unique,          -- url-safe name, e.g. 'razorpay'
  name          text not null,
  website       text,
  cin           text unique,                   -- MCA corporate identity number, when known
  created_at    timestamptz not null default now()
);

create table sources (
  id            bigint generated always as identity primary key,
  url           text not null unique,
  source_name   text not null,                 -- e.g. 'MCA', 'Entrackr', 'Greenhouse job board'
  published_at  date,                          -- when the source published it, if stated
  retrieved_at  timestamptz not null,          -- when we fetched it
  content_hash  text                           -- detects changed pages on re-fetch
);

create table claims (
  id                 bigint generated always as identity primary key,
  company_id         bigint not null references companies(id) on delete cascade,
  field              text not null,             -- e.g. 'funding_round', 'incorporated_on', 'founder'
  value              text,                      -- null only when label = 'unavailable'
  label              claim_label not null,
  source_id          bigint references sources(id),
  quote              text,                      -- exact source text the value came from
  extraction_method  text not null,             -- 'ats_api', 'mca_bulk', 'llm:gemini-x', 'manual', 'calc:<name>'
  method_note        text,                      -- required for estimates: how it was derived
  stale_after        timestamptz,               -- freshness limit; greyed out and re-checked after this
  superseded_by      bigint references claims(id),
  created_at         timestamptz not null default now(),

  -- Unavailable means "searched and not found": no value, no quote.
  constraint unavailable_has_no_value check (
    label <> 'unavailable' or (value is null and quote is null)
  ),
  -- Verified and reported facts must cite a source and quote it.
  constraint sourced_claims_have_quote check (
    label not in ('verified', 'reported') or (source_id is not null and quote is not null and value is not null)
  ),
  -- Estimates must say how they were made.
  constraint estimates_show_method check (
    label <> 'estimate' or (method_note is not null and value is not null)
  )
);

create index claims_company_field on claims(company_id, field) where superseded_by is null;

-- Public correction log: every "Report an error" and what we did about it.
create table corrections (
  id           bigint generated always as identity primary key,
  claim_id     bigint not null references claims(id),
  reported_at  timestamptz not null default now(),
  reason       text not null,
  status       text not null default 'open' check (status in ('open', 'fixed', 'rejected')),
  resolution   text,
  resolved_at  timestamptz
);
