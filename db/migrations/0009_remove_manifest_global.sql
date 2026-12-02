-- Manifest Global was added from an extension request, then reviewed by hand
-- and excluded (see data/excluded.csv). Jobs, claims and news go with it
-- (on delete cascade).
update company_requests
   set status = 'not_a_fit', company_slug = null, role_job_id = null,
       note = 'Reviewed by hand: a group of six education businesses, not a startup.'
 where company_slug = 'manifest';
delete from companies where slug = 'manifest';
