-- FAYO 0.4.4 / Build 8
-- Safe, idempotent, non-destructive Supabase security & integrity migration.
-- Builds on FAYO-0.4.2-supabase.sql, FAYO-0.4.3-supabase.sql, and the live function
-- audit CSV (Supabase_Audit_Functions_Query14_024f94d0.csv).
--
-- IMPORTANT:
-- 1) Does NOT drop or delete any existing tables, rows, reports, PRO codes, users, or functions.
-- 2) Run once in Supabase SQL Editor for project jxuznfuwfyyczcwzztpd.
-- 3) Review the final verification SELECT output at the bottom after running.
-- 4) Never place service_role keys or database passwords in client code.

BEGIN;

-- A) Ensure leaderboard_profiles exists with private table lock (accessed via RPCs only)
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

-- B) Canonical admin check helper bound strictly to verified primary admin email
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

-- C) Monotonic study timer writer (prevents older pagehide writes from overwriting newer state)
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

-- D) Monotonic deep-work timer guard on general_planner_items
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
DO $block$
BEGIN
  IF to_regclass('public.general_planner_items') IS NOT NULL THEN
    DROP TRIGGER IF EXISTS fayo_keep_latest_deep_work_timer_trigger ON public.general_planner_items;
    CREATE TRIGGER fayo_keep_latest_deep_work_timer_trigger
    BEFORE UPDATE ON public.general_planner_items
    FOR EACH ROW EXECUTE FUNCTION public.fayo_keep_latest_deep_work_timer();
  END IF;
END;
$block$;

-- E) Server-computed Leaderboard XP RPCs (never trusts client XP, never leaks emails)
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

-- F) FIX from CSV audit: fayo_get_online_count() previously counted ALL workspaces.
--    Filter strictly to student profiles when workspace column exists.
DO $block$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public' AND table_name = 'fayo_profiles' AND column_name = 'workspace'
  ) THEN
    EXECUTE $sql$
      CREATE OR REPLACE FUNCTION public.fayo_get_online_count()
      RETURNS integer
      LANGUAGE plpgsql
      SECURITY DEFINER
      SET search_path = ''
      AS $fn$
      DECLARE
        v_count integer;
      BEGIN
        IF auth.uid() IS NULL THEN
          RAISE EXCEPTION 'Authentication required' USING ERRCODE = '42501';
        END IF;

        SELECT COUNT(*)::integer
          INTO v_count
          FROM public.fayo_profiles
         WHERE updated_at >= now() - interval '2 minutes'
           AND coalesce(workspace, 'student') = 'student';

        RETURN COALESCE(v_count, 0);
      END;
      $fn$;
    $sql$;
  ELSE
    RAISE NOTICE 'SKIPPED workspace filter on fayo_get_online_count: fayo_profiles.workspace column not found';
  END IF;
END;
$block$;

-- G) Dynamic overload-safe permission lockdown across ALL overloads of FAYO RPCs
DO $block$
DECLARE
  r record;
BEGIN
  FOR r IN
    SELECT p.oid::regprocedure AS sig
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public'
      AND p.proname = ANY (ARRAY[
        'fayo_is_admin',
        'fayo_get_install_count',
        'fayo_get_online_count',
        'fayo_touch_presence',
        'fayo_get_timer_state',
        'fayo_save_timer_state',
        'fayo_redeem_pro_code',
        'fayo_register_install',
        'fayo_save_study_session',
        'fayo_v3_app_status',
        'fayo_sync_leaderboard_profile',
        'fayo_get_leaderboard'
      ])
  LOOP
    EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC, anon', r.sig);
    EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO authenticated', r.sig);
  END LOOP;
END;
$block$;

-- H) CRITICAL SECURITY FIX from CSV audit:
--    Lock down legacy fayo_v4_import_offline_session overloads (unused by client).
--    The p_email overload is SECURITY DEFINER without auth.uid() / JWT email check;
--    revoke EXECUTE from PUBLIC, anon, and authenticated (non-destructive: keeps function intact).
DO $block$
DECLARE
  r record;
BEGIN
  FOR r IN
    SELECT p.oid::regprocedure AS sig,
           pg_get_function_identity_arguments(p.oid) AS args
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public'
      AND p.proname = 'fayo_v4_import_offline_session'
  LOOP
    IF r.args ILIKE 'p_email %' OR r.args LIKE 'text, text, integer%' THEN
      EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC, anon, authenticated', r.sig);
      RAISE NOTICE 'LOCKED DOWN insecure overload (no auth.uid check): %', r.sig;
    ELSE
      EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC, anon', r.sig);
      EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO authenticated', r.sig);
    END IF;
  END LOOP;
END;
$block$;

-- I) Protect fayo_profiles PRO entitlement columns from direct client modification
DO $block$
BEGIN
  IF to_regclass('public.fayo_profiles') IS NOT NULL THEN
    ALTER TABLE public.fayo_profiles ENABLE ROW LEVEL SECURITY;
    REVOKE ALL ON TABLE public.fayo_profiles FROM anon;
    -- Revoke each entitlement column only when that column exists.
    -- This avoids aborting the whole migration on schemas where the optional
    -- pro_expires_at column has not yet been created.
    IF EXISTS (
      SELECT 1 FROM information_schema.columns
      WHERE table_schema = 'public' AND table_name = 'fayo_profiles' AND column_name = 'is_pro'
    ) AND EXISTS (
      SELECT 1 FROM information_schema.columns
      WHERE table_schema = 'public' AND table_name = 'fayo_profiles' AND column_name = 'pro_expires_at'
    ) THEN
      REVOKE UPDATE (is_pro, pro_expires_at) ON TABLE public.fayo_profiles FROM PUBLIC, anon, authenticated;
    ELSIF EXISTS (
      SELECT 1 FROM information_schema.columns
      WHERE table_schema = 'public' AND table_name = 'fayo_profiles' AND column_name = 'is_pro'
    ) THEN
      REVOKE UPDATE (is_pro) ON TABLE public.fayo_profiles FROM PUBLIC, anon, authenticated;
    ELSIF EXISTS (
      SELECT 1 FROM information_schema.columns
      WHERE table_schema = 'public' AND table_name = 'fayo_profiles' AND column_name = 'pro_expires_at'
    ) THEN
      REVOKE UPDATE (pro_expires_at) ON TABLE public.fayo_profiles FROM PUBLIC, anon, authenticated;
    END IF;
    IF NOT EXISTS (
      SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'fayo_profiles' AND cmd = 'SELECT'
    ) THEN
      CREATE POLICY fayo_profiles_select_own ON public.fayo_profiles
        FOR SELECT TO authenticated
        USING (user_id = auth.uid());
    END IF;
  END IF;
END;
$block$;

-- J) Ensure general_planner_items has strict per-user RLS
DO $block$
BEGIN
  IF to_regclass('public.general_planner_items') IS NOT NULL THEN
    ALTER TABLE public.general_planner_items ENABLE ROW LEVEL SECURITY;
    REVOKE ALL ON TABLE public.general_planner_items FROM anon;
    IF NOT EXISTS (
      SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'general_planner_items'
    ) THEN
      CREATE POLICY fayo_general_planner_select_own ON public.general_planner_items
        FOR SELECT TO authenticated
        USING (lower(user_email) = lower(coalesce(auth.jwt() ->> 'email', '')));
      CREATE POLICY fayo_general_planner_insert_own ON public.general_planner_items
        FOR INSERT TO authenticated
        WITH CHECK (lower(user_email) = lower(coalesce(auth.jwt() ->> 'email', '')));
      CREATE POLICY fayo_general_planner_update_own ON public.general_planner_items
        FOR UPDATE TO authenticated
        USING (lower(user_email) = lower(coalesce(auth.jwt() ->> 'email', '')))
        WITH CHECK (lower(user_email) = lower(coalesce(auth.jwt() ->> 'email', '')));
      CREATE POLICY fayo_general_planner_delete_own ON public.general_planner_items
        FOR DELETE TO authenticated
        USING (lower(user_email) = lower(coalesce(auth.jwt() ->> 'email', '')));
    END IF;
  END IF;
END;
$block$;

-- K) Close anonymous read on fayo_study_rooms (found open HTTP 200 in live audit; unused by client)
--    Keep authenticated SELECT intact so existing room features are not broken.
DO $block$
BEGIN
  IF to_regclass('public.fayo_study_rooms') IS NOT NULL THEN
    ALTER TABLE public.fayo_study_rooms ENABLE ROW LEVEL SECURITY;
    REVOKE ALL ON TABLE public.fayo_study_rooms FROM anon;
    GRANT SELECT ON TABLE public.fayo_study_rooms TO authenticated;
  END IF;
END;
$block$;

-- L) Secure release announcement tables (app_releases and fayo_app_releases)
DO $block$
DECLARE rel_tbl text;
BEGIN
  FOREACH rel_tbl IN ARRAY ARRAY['app_releases', 'fayo_app_releases']
  LOOP
    IF to_regclass('public.' || rel_tbl) IS NOT NULL THEN
      EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', rel_tbl);
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM PUBLIC, anon', rel_tbl);
      EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.%I TO authenticated', rel_tbl);
      IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = rel_tbl AND cmd = 'SELECT'
      ) THEN
        EXECUTE format(
          'CREATE POLICY %I ON public.%I FOR SELECT TO authenticated USING (auth.uid() IS NOT NULL)',
          rel_tbl || '_auth_read', rel_tbl
        );
      END IF;
      IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = rel_tbl AND cmd = 'INSERT'
      ) THEN
        EXECUTE format(
          'CREATE POLICY %I ON public.%I FOR INSERT TO authenticated WITH CHECK (public.fayo_is_admin())',
          rel_tbl || '_admin_insert', rel_tbl
        );
      END IF;
      IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = rel_tbl AND cmd = 'UPDATE'
      ) THEN
        EXECUTE format(
          'CREATE POLICY %I ON public.%I FOR UPDATE TO authenticated USING (public.fayo_is_admin()) WITH CHECK (public.fayo_is_admin())',
          rel_tbl || '_admin_update', rel_tbl
        );
      END IF;
      IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = rel_tbl AND cmd = 'DELETE'
      ) THEN
        EXECUTE format(
          'CREATE POLICY %I ON public.%I FOR DELETE TO authenticated USING (public.fayo_is_admin())',
          rel_tbl || '_admin_delete', rel_tbl
        );
      END IF;
    END IF;
  END LOOP;
END;
$block$;

-- M) Enable RLS on remaining core tables that already have policies
DO $block$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['fayo_pro_codes','fayo_installs','app_presence','study_sessions']
  LOOP
    IF to_regclass('public.' || t) IS NULL THEN
      RAISE NOTICE 'SKIPPED (table not found): public.%', t;
    ELSIF EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = t) THEN
      EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
    ELSE
      RAISE NOTICE 'REVIEW MANUALLY: public.% has no policies; RLS left unchanged', t;
    END IF;
  END LOOP;
END;
$block$;

-- N) Permanent study_sessions reports guard (append-only: blocks DELETE/TRUNCATE)
DO $block$
DECLARE p record;
BEGIN
  IF to_regclass('public.study_sessions') IS NOT NULL THEN
    FOR p IN
      SELECT policyname FROM pg_policies
      WHERE schemaname = 'public' AND tablename = 'study_sessions' AND cmd = 'DELETE'
    LOOP
      EXECUTE format('DROP POLICY %I ON public.study_sessions', p.policyname);
    END LOOP;
    REVOKE DELETE, TRUNCATE ON TABLE public.study_sessions FROM PUBLIC, anon, authenticated, service_role;
  END IF;
END;
$block$;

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

DO $block$
BEGIN
  IF to_regclass('public.study_sessions') IS NOT NULL THEN
    DROP TRIGGER IF EXISTS fayo_prevent_study_session_delete_trigger ON public.study_sessions;
    CREATE TRIGGER fayo_prevent_study_session_delete_trigger
    BEFORE DELETE ON public.study_sessions
    FOR EACH ROW EXECUTE FUNCTION public.fayo_prevent_study_session_delete();
  END IF;
END;
$block$;

COMMIT;

-- O) Non-destructive verification queries
SELECT
  has_function_privilege('authenticated', 'public.fayo_is_admin()', 'EXECUTE') AS auth_can_check_admin,
  has_function_privilege('anon', 'public.fayo_is_admin()', 'EXECUTE') AS anon_can_check_admin,
  has_table_privilege('anon', 'public.fayo_study_rooms', 'SELECT') AS anon_can_read_study_rooms,
  has_table_privilege('authenticated', 'public.study_sessions', 'DELETE') AS auth_can_delete_reports,
  has_table_privilege('service_role', 'public.study_sessions', 'DELETE') AS service_can_delete_reports,
  EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='study_sessions' AND cmd='DELETE') AS study_sessions_has_delete_policy,
  EXISTS (SELECT 1 FROM pg_trigger WHERE tgrelid='public.study_sessions'::regclass AND tgname='fayo_prevent_study_session_delete_trigger' AND tgenabled <> 'D') AS permanent_report_trigger_enabled,
  EXISTS (SELECT 1 FROM pg_trigger WHERE tgrelid='public.general_planner_items'::regclass AND tgname='fayo_keep_latest_deep_work_timer_trigger' AND tgenabled <> 'D') AS deep_work_timer_guard_enabled;

SELECT p.oid::regprocedure AS function_signature,
       p.prosecdef AS security_definer,
       has_function_privilege('anon', p.oid, 'EXECUTE') AS anon_execute,
       has_function_privilege('authenticated', p.oid, 'EXECUTE') AS authenticated_execute
  FROM pg_proc p
  JOIN pg_namespace n ON n.oid = p.pronamespace
 WHERE n.nspname = 'public'
   AND (p.prosecdef = true OR p.proname LIKE 'fayo_%')
 ORDER BY 1;
