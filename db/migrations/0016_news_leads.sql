-- Full articles from outlets' own interfaces (Inc42 search, full-text RSS feeds),
-- stored as news items with the article's opening paragraphs that name the
-- company. Funding and founding facts are read from this lead and quote it; the
-- reader is sent to the article for the rest.

alter table news_items add column if not exists lead text;            -- opening paragraphs naming the company, at most ~1,600 chars
alter table news_items add column if not exists entity_check text;    -- e.g. 'names its website zepto.com', for names that are ordinary words
