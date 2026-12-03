-- Visitors can now bring an Anthropic (Claude) or OpenAI (GPT) key as well as a
-- Gemini one. The key still never reaches us; only the model's name and answer
-- do, and fetchers/accept_contributions.py checks the answer the same way
-- whichever model wrote it. Widen the model-name check to match
-- fetchers/intel/contributions.py (MODEL_RE) and /api/ai/contribute.

-- Drop the old check by what it says rather than by its generated name.
do $$
declare c record;
begin
  for c in select conname from pg_constraint
           where conrelid = 'ai_contributions'::regclass and contype = 'c'
             and pg_get_constraintdef(oid) like '%gemini-%'
  loop
    execute format('alter table ai_contributions drop constraint %I', c.conname);
  end loop;
end $$;
alter table ai_contributions add constraint ai_contributions_model_check
  check (model ~ '^(gemini|claude|gpt)-[a-z0-9.-]{1,60}$');
