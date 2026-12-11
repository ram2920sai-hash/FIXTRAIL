create table if not exists public.fixtrail_jobs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  title text not null check (char_length(title) between 1 and 100),
  stages jsonb not null default '[]'::jsonb check (jsonb_typeof(stages) = 'array'),
  created_at timestamptz not null default now()
);

alter table public.fixtrail_jobs enable row level security;
revoke all on public.fixtrail_jobs from anon;
grant select, insert, update on public.fixtrail_jobs to authenticated;

drop policy if exists "Owners manage their repairs" on public.fixtrail_jobs;
create policy "Owners manage their repairs"
  on public.fixtrail_jobs for all to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);
