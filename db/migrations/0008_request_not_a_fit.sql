-- Requests for companies that aren't startups we cover (listed, dissolved,
-- too old or large, or based outside India with no roles here).
alter table company_requests drop constraint company_requests_status_check;
alter table company_requests add constraint company_requests_status_check
  check (status in ('pending', 'added', 'exists', 'no_website', 'not_a_fit', 'failed'));
