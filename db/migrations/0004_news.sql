-- News headlines about each company, labelled Reported. We store only the
-- headline, outlet, date and link, and send readers to the original article.

create table news_items (
  id            bigint generated always as identity primary key,
  company_id    bigint not null references companies(id) on delete cascade,
  title         text not null,
  url           text not null,
  outlet        text,
  published_at  timestamptz,
  category      text not null default 'other'
                check (category in ('funding', 'layoffs', 'acquisition', 'partnership', 'leadership', 'financials', 'legal', 'other')),
  amount        text,               -- e.g. '$8 million', only when it appears in the headline
  retrieved_at  timestamptz not null default now(),
  hidden        boolean not null default false,   -- set when a headline turns out not to be about this company
  unique (company_id, url)
);

create index news_recent on news_items(company_id, published_at desc) where not hidden;

alter table news_items enable row level security;
create policy "public read" on news_items for select using (true);
