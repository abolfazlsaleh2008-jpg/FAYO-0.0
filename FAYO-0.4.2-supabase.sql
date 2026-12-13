-- FAYO 0.4.2 / Build 6
-- Safe migration based on the latest supplied Supabase audit.
-- Does not delete application data, reports, PRO codes, or user profiles.
-- Re-runnable: every statement is idempotent and nothing deletes data, reports, codes or profiles.
-- NOTE: reports are permanent. While an account still has reports, deleting that user from
-- the Auth dashboard fails on purpose (the delete guard below). To remove such a user, a
-- project owner must disable fayo_prevent_study_session_delete_trigger manually first.
BEGIN;

-- A) Create the leaderboard table because it was absent from the latest table audit,
-- while the client already calls both leaderboard RPCs.
CREATE TABLE IF NOT EXISTS public.leaderboard_profiles (
  email text PRIMARY KEY,
  full_name text NOT NULL,
  avatar text NOT NULL DEFAULT '🎓',
  xp bigint NOT NULL DEFAULT 0 CHECK (xp >= 0),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_leaderboard_profiles_xp_updated_at
  ON public.leaderboard_profiles (xp DESC, updated_at DESC);
ALTER TABLE public.leaderboard_profiles ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.leaderboard_profiles FROM PUBLIC, anon, authenticated;

-- B) Authenticated users can ask whether their signed-in account is the administrator.
CREATE OR REPLACE FUNCTION public.fayo_is_admin()
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
  SELECT auth.uid() IS NOT NULL
     AND lower(coalesce(auth.jwt() ->> 'email', '')) = 'abwalfzls2@gmail.com';
$function$;
REVOKE ALL ON FUNCTION public.fayo_is_admin() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.fayo_is_admin() TO authenticated;

-- C) Save timer snapshots monotonically; a stale pagehide request cannot overwrite a newer one.
CREATE OR REPLACE FUNCTION public.fayo_save_timer_state(p_timer_state jsonb)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $function$
DECLARE
  v_email text;
  v_timer jsonb;
  v_updated numeric;
  v_rows integer;
BEGIN
  IF auth.uid() IS NULL THEN
    RAISE EXCEPTION 'authentication_required' USING ERRCODE = '42501';
  END IF;
  v_email := lower(coalesce(auth.jwt() ->> 'email', ''));
  IF v_email = '' THEN
    RAISE EXCEPTION 'verified_email_required' USING ERRCODE = '42501';
  END IF;
  IF p_timer_state IS NULL OR jsonb_typeof(p_timer_state) <> 'object' THEN
    RAISE EXCEPTION 'invalid_timer_state';
  END IF;

  v_timer := p_timer_state;
  BEGIN
    v_updated := NULLIF(v_timer ->> 'updatedAt', '')::numeric;
  EXCEPTION WHEN OTHERS THEN
    RAISE EXCEPTION 'invalid_timer_timestamp';
  END;
  IF v_updated IS NULL THEN
    v_updated := floor(extract(epoch FROM clock_timestamp()) * 1000);
  END IF;
  IF v_updated < 0 OR v_updated > 9007199254740991 THEN
    RAISE EXCEPTION 'invalid_timer_timestamp';
  END IF;
  v_timer := jsonb_set(v_timer, '{updatedAt}', to_jsonb(v_updated::bigint), true);

  INSERT INTO public.fayo_profiles(user_id, email, timer_state, updated_at)
  VALUES (auth.uid(), v_email, v_timer, now())
  ON CONFLICT (user_id) DO UPDATE
    SET email = EXCLUDED.email,
        timer_state = EXCLUDED.timer_state,
        updated_at = now()
    WHERE CASE
      WHEN coalesce(public.fayo_profiles.timer_state ->> 'updatedAt', '') ~ '^[0-9]{1,16}$'
        THEN (public.fayo_profiles.timer_state ->> 'updatedAt')::numeric
      ELSE 0
    END < (EXCLUDED.timer_state ->> 'updatedAt')::numeric;

  GET DIAGNOSTICS v_rows = ROW_COUNT;
  RETURN jsonb_build_object('ok', true, 'stale', v_rows = 0);
END;
$function$;
REVOKE ALL ON FUNCTION public.fayo_save_timer_state(jsonb) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.fayo_save_timer_state(jsonb) TO authenticated;

-- D) Do not allow an older deep-work timer upsert to replace a newer snapshot.
CREATE OR REPLACE FUNCTION public.fayo_keep_latest_deep_work_timer()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $function$
BEGIN
  IF OLD.item_type = 'deep_work_timer'
     AND NEW.item_type = 'deep_work_timer'
     AND coalesce(NEW.updated_at, '-infinity'::timestamptz)
         <= coalesce(OLD.updated_at, '-infinity'::timestamptz) THEN
    RETURN NULL;
  END IF;
  RETURN NEW;
END;
$function$;
REVOKE ALL ON FUNCTION public.fayo_keep_latest_deep_work_timer() FROM PUBLIC, anon, authenticated, service_role;
DROP TRIGGER IF EXISTS fayo_keep_latest_deep_work_timer_trigger ON public.general_planner_items;
CREATE TRIGGER fayo_keep_latest_deep_work_timer_trigger
BEFORE UPDATE ON public.general_planner_items
FOR EACH ROW EXECUTE FUNCTION public.fayo_keep_latest_deep_work_timer();

-- E) Server-calculated leaderboard XP. The browser never supplies XP values.
CREATE OR REPLACE FUNCTION public.fayo_sync_leaderboard_profile(
  p_full_name text,
  p_avatar text DEFAULT '🎓'
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $function$
DECLARE
  v_email text;
  v_xp bigint;
BEGIN
  IF auth.uid() IS NULL THEN
    RAISE EXCEPTION 'authentication_required' USING ERRCODE = '42501';
  END IF;
  v_email := lower(coalesce(auth.jwt() ->> 'email', ''));
  IF v_email = '' THEN
    RAISE EXCEPTION 'verified_email_required' USING ERRCODE = '42501';
  END IF;

  SELECT coalesce(sum(minutes::bigint * 2 + tests::bigint * 3 + descriptive::bigint * 4), 0)
    INTO v_xp
    FROM public.study_sessions
   WHERE lower(user_email) = v_email;

  INSERT INTO public.leaderboard_profiles(email, full_name, avatar, xp, updated_at)
  VALUES (
    v_email,
    left(coalesce(nullif(trim(p_full_name), ''), split_part(v_email, '@', 1)), 120),
    left(coalesce(nullif(p_avatar, ''), '🎓'), 32),
    greatest(v_xp, 0),
    now()
  )
  ON CONFLICT (email) DO UPDATE
    SET full_name = EXCLUDED.full_name,
        avatar = EXCLUDED.avatar,
        xp = EXCLUDED.xp,
        updated_at = now();

  RETURN jsonb_build_object('ok', true, 'xp', v_xp);
END;
$function$;
REVOKE ALL ON FUNCTION public.fayo_sync_leaderboard_profile(text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.fayo_sync_leaderboard_profile(text, text) TO authenticated;

-- Return only display fields; never expose account email addresses.
CREATE OR REPLACE FUNCTION public.fayo_get_leaderboard()
RETURNS TABLE(full_name text, avatar text, xp bigint, is_me boolean)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $function$
  SELECT lp.full_name,
         lp.avatar,
         lp.xp,
         (lower(lp.email) = lower(coalesce(auth.jwt() ->> 'email', ''))) AS is_me
    FROM public.leaderboard_profiles AS lp
   ORDER BY lp.xp DESC, lp.updated_at DESC
   LIMIT 100;
$function$;
REVOKE ALL ON FUNCTION public.fayo_get_leaderboard() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.fayo_get_leaderboard() TO authenticated;

-- F) Explicit permissions for the exact RPCs used by this release.
-- Each statement runs only if that exact signature exists, so a name/signature
-- difference in the live database cannot abort (roll back) the whole migration.
DO $block$
DECLARE r record;
BEGIN
  FOR r IN SELECT * FROM (VALUES
    ('public.fayo_get_install_count()'),
    ('public.fayo_get_timer_state()'),
    ('public.fayo_redeem_pro_code(text)'),
    ('public.fayo_register_install(text, text, text)'),
    ('public.fayo_save_study_session(text, integer, integer, integer, text, text, text)'),
    ('public.fayo_v3_app_status()')
  ) AS t(sig)
  LOOP
    IF to_regprocedure(r.sig) IS NULL THEN
      RAISE NOTICE 'SKIPPED (function not found, check manually): %', r.sig;
    ELSE
      EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC, anon', r.sig);
      EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO authenticated', r.sig);
    END IF;
  END LOOP;
END;
$block$;

-- G) Keep the app's core tables protected by RLS.
-- RLS is switched on only for tables that already have at least one policy. Turning it
-- on for a table with NO policy would hide every row from the app, so those tables are
-- reported with a NOTICE instead of being changed. The client reads these tables:
-- fayo_profiles, study_sessions, general_planner_items, app_releases (plus the others below).
DO $block$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['fayo_profiles','fayo_pro_codes','fayo_installs','fayo_app_releases',
                           'app_releases','fayo_study_rooms','app_presence','study_sessions',
                           'general_planner_items']
  LOOP
    IF to_regclass('public.' || t) IS NULL THEN
      RAISE NOTICE 'SKIPPED (table not found): public.%', t;
    ELSIF EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename=t) THEN
      EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
    ELSE
      RAISE NOTICE 'REVIEW MANUALLY: public.% has no policies; RLS left unchanged', t;
    END IF;
  END LOOP;
END;
$block$;

-- H) Reports are append-only: remove DELETE policies and all API-role DELETE/TRUNCATE grants.
DO $block$
DECLARE p record;
BEGIN
  FOR p IN
    SELECT policyname FROM pg_policies
     WHERE schemaname = 'public' AND tablename = 'study_sessions' AND cmd = 'DELETE'
  LOOP
    EXECUTE format('DROP POLICY %I ON public.study_sessions', p.policyname);
  END LOOP;
END;
$block$;
REVOKE DELETE, TRUNCATE ON TABLE public.study_sessions FROM PUBLIC, anon, authenticated, service_role;

CREATE OR REPLACE FUNCTION public.fayo_prevent_study_session_delete()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $function$
BEGIN
  RAISE EXCEPTION 'study_session_reports_are_permanent' USING ERRCODE = '55000';
END;
$function$;
REVOKE ALL ON FUNCTION public.fayo_prevent_study_session_delete() FROM PUBLIC, anon, authenticated, service_role;
DROP TRIGGER IF EXISTS fayo_prevent_study_session_delete_trigger ON public.study_sessions;
CREATE TRIGGER fayo_prevent_study_session_delete_trigger
BEFORE DELETE ON public.study_sessions
FOR EACH ROW EXECUTE FUNCTION public.fayo_prevent_study_session_delete();

COMMIT;

-- I) Verification queries. Expected booleans are included in comments.
SELECT
  has_function_privilege('authenticated', 'public.fayo_is_admin()', 'EXECUTE') AS authenticated_can_check_admin,
  has_function_privilege('anon', 'public.fayo_is_admin()', 'EXECUTE') AS anon_can_check_admin,
  has_function_privilege('authenticated', 'public.fayo_save_study_session(text,integer,integer,integer,text,text,text)', 'EXECUTE') AS authenticated_can_save_study_session,
  has_function_privilege('anon', 'public.fayo_save_study_session(text,integer,integer,integer,text,text,text)', 'EXECUTE') AS anon_can_save_study_session,
  has_table_privilege('authenticated', 'public.study_sessions', 'DELETE') AS authenticated_can_delete_reports,
  has_table_privilege('service_role', 'public.study_sessions', 'DELETE') AS service_role_can_delete_reports,
  has_table_privilege('authenticated', 'public.study_sessions', 'TRUNCATE') AS authenticated_can_truncate_reports,
  has_table_privilege('service_role', 'public.study_sessions', 'TRUNCATE') AS service_role_can_truncate_reports,
  EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='study_sessions' AND cmd='DELETE') AS study_sessions_has_delete_policy,
  EXISTS (SELECT 1 FROM pg_trigger WHERE tgrelid='public.study_sessions'::regclass AND tgname='fayo_prevent_study_session_delete_trigger' AND tgenabled <> 'D') AS permanent_report_trigger_enabled,
  EXISTS (SELECT 1 FROM pg_trigger WHERE tgrelid='public.general_planner_items'::regclass AND tgname='fayo_keep_latest_deep_work_timer_trigger' AND tgenabled <> 'D') AS deep_work_timer_stale_write_guard_enabled;

SELECT p.oid::regprocedure AS function_signature, p.prosecdef AS security_definer,
       p.proconfig AS function_settings,
       has_function_privilege('anon', p.oid, 'EXECUTE') AS anon_execute,
       has_function_privilege('authenticated', p.oid, 'EXECUTE') AS authenticated_execute
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE n.nspname='public' AND p.prosecdef=true ORDER BY 1;
