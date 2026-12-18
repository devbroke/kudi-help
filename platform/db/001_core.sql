-- Straylink closed platform: access tiers, zones, invitations, cases, audit.
-- See docs/en/THREAT_MODEL.md. Rules enforced here, in the database, so that a bug in
-- the API layer cannot leak exact points:
--   * the API role has no table privileges at all, only EXECUTE on the functions below;
--   * an exact point is stored encrypted with a key that is never stored in the database:
--     the API passes it per session (app.point_key) from its own secret storage;
--   * every read of an exact point is logged and rate limited; bulk reading raises an alert;
--   * exact points of closed cases are deleted after a retention period;
--   * the public layer is counts per zone, delayed and thresholded.
--
-- Session settings the API sets after authenticating a member:
--   app.member_id  uuid of the member
--   app.point_key  encryption key for exact points

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE SCHEMA IF NOT EXISTS app;

DO $$ BEGIN
  CREATE ROLE straylink_api NOLOGIN;
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- Tiers: 1 registered (pseudonym), 2 verified volunteer, 3 partner coordinator.
CREATE TABLE app.members (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  pseudonym   text NOT NULL UNIQUE CHECK (length(pseudonym) BETWEEN 2 AND 40),
  tier        smallint NOT NULL CHECK (tier BETWEEN 1 AND 3),
  invited_by  uuid[] NOT NULL DEFAULT '{}',
  created_at  date NOT NULL DEFAULT current_date,
  revoked_at  timestamptz
);

-- A zone is a district of a city, e.g. tbilisi:vake. Cities are counted as zones too (tbilisi:*).
CREATE TABLE app.zones (
  id        text PRIMARY KEY CHECK (id ~ '^[a-z_]+:([a-z_]+|\*)$'),
  city      text NOT NULL GENERATED ALWAYS AS (split_part(id, ':', 1)) STORED
);

-- T2 volunteers see exact points in 1-3 zones.
CREATE TABLE app.member_zones (
  member_id uuid REFERENCES app.members(id) ON DELETE CASCADE,
  zone_id   text REFERENCES app.zones(id),
  PRIMARY KEY (member_id, zone_id)
);

-- T3 coordinators see their whole city.
CREATE TABLE app.member_cities (
  member_id uuid REFERENCES app.members(id) ON DELETE CASCADE,
  city      text NOT NULL,
  PRIMARY KEY (member_id, city)
);

CREATE TABLE app.invitations (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  token_hash  bytea NOT NULL UNIQUE,
  tier        smallint NOT NULL CHECK (tier BETWEEN 1 AND 3),
  zones       text[] NOT NULL DEFAULT '{}',
  cities      text[] NOT NULL DEFAULT '{}',
  created_by  uuid NOT NULL REFERENCES app.members(id),
  expires_at  timestamptz NOT NULL DEFAULT now() + interval '7 days',
  used_by     uuid REFERENCES app.members(id)
);

CREATE TABLE app.vouches (
  invitation_id uuid REFERENCES app.invitations(id) ON DELETE CASCADE,
  member_id     uuid REFERENCES app.members(id),
  PRIMARY KEY (invitation_id, member_id)
);

CREATE TABLE app.cases (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  zone_id     text NOT NULL REFERENCES app.zones(id),
  species     text NOT NULL CHECK (species IN ('dog', 'cat')),
  status      text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
  created_by  uuid NOT NULL REFERENCES app.members(id),
  created_on  date NOT NULL DEFAULT current_date,   -- day precision only
  closed_on   date,
  exact_point bytea,                                -- pgp_sym_encrypt('lat,lon', app.point_key)
  approved    boolean NOT NULL DEFAULT false,       -- moderation by T3 before the public layer
  confirmations smallint NOT NULL DEFAULT 0
);

CREATE TABLE app.view_log (
  id        bigserial PRIMARY KEY,
  member_id uuid NOT NULL REFERENCES app.members(id),
  case_id   uuid NOT NULL REFERENCES app.cases(id) ON DELETE CASCADE,
  viewed_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE app.alerts (
  id         bigserial PRIMARY KEY,
  member_id  uuid NOT NULL REFERENCES app.members(id),
  reason     text NOT NULL,
  raised_at  timestamptz NOT NULL DEFAULT now()
);

-- No direct table access for the API; row level security as a second line of defence.
ALTER TABLE app.members      ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.zones        ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.member_zones ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.member_cities ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.invitations  ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.vouches      ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.cases        ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.view_log     ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.alerts       ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ALL TABLES IN SCHEMA app FROM PUBLIC, straylink_api;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA app FROM PUBLIC, straylink_api;
GRANT USAGE ON SCHEMA app TO straylink_api;

-- Limits.
CREATE TABLE app.settings (key text PRIMARY KEY, value int NOT NULL);
ALTER TABLE app.settings ENABLE ROW LEVEL SECURITY;
INSERT INTO app.settings VALUES
  ('max_zones_t2', 3),
  ('views_per_hour', 30),       -- exact point reads per member per hour
  ('alert_views_per_hour', 15), -- distinct cases in one zone per hour that raise an alert
  ('vouches_required', 2),
  ('retention_days', 45),       -- exact point kept this long after a case is closed
  ('public_delay_days', 14),
  ('public_threshold', 3),
  ('confirmations_required', 2),
  ('new_member_cases_per_day', 3);

CREATE FUNCTION app.setting(k text) RETURNS int LANGUAGE sql STABLE AS
$$ SELECT value FROM app.settings WHERE key = k $$;

-- The member of the current session, or an error.
CREATE FUNCTION app.me() RETURNS app.members
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = app, public AS $$
DECLARE m app.members;
BEGIN
  SELECT * INTO m FROM app.members
   WHERE id = nullif(current_setting('app.member_id', true), '')::uuid AND revoked_at IS NULL;
  IF NOT FOUND THEN RAISE EXCEPTION 'not authenticated' USING ERRCODE = '28000'; END IF;
  RETURN m;
END $$;

CREATE FUNCTION app.point_key() RETURNS text LANGUAGE plpgsql STABLE AS $$
DECLARE k text := current_setting('app.point_key', true);
BEGIN
  IF k IS NULL OR length(k) < 32 THEN RAISE EXCEPTION 'point key is not set'; END IF;
  RETURN k;
END $$;

-- ---------------------------------------------------------------- invitations

-- Creates an invitation and returns the one-time token. Only T2+ may invite, only up to
-- their own tier, and only into zones or cities they themselves cover.
CREATE FUNCTION app.create_invitation(p_tier int, p_zones text[] DEFAULT '{}', p_cities text[] DEFAULT '{}')
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, public AS $$
DECLARE
  m app.members := app.me();
  token text := encode(gen_random_bytes(24), 'hex');
  inv uuid;
BEGIN
  IF m.tier < 2 OR p_tier > m.tier THEN RAISE EXCEPTION 'not allowed to invite at this tier'; END IF;
  IF p_tier = 2 AND (cardinality(p_zones) = 0 OR cardinality(p_zones) > setting('max_zones_t2')) THEN
    RAISE EXCEPTION 'a volunteer needs 1 to % zones', setting('max_zones_t2');
  END IF;
  IF p_tier = 3 AND cardinality(p_cities) = 0 THEN RAISE EXCEPTION 'a coordinator needs a city'; END IF;
  IF m.tier = 2 AND EXISTS (SELECT 1 FROM unnest(p_zones) z
                            WHERE z NOT IN (SELECT zone_id FROM member_zones WHERE member_id = m.id)) THEN
    RAISE EXCEPTION 'can only invite into own zones';
  END IF;
  IF m.tier = 3 AND (EXISTS (SELECT 1 FROM unnest(p_zones) z
                             WHERE split_part(z, ':', 1) NOT IN (SELECT city FROM member_cities WHERE member_id = m.id))
                     OR EXISTS (SELECT 1 FROM unnest(p_cities) c
                                WHERE c NOT IN (SELECT city FROM member_cities WHERE member_id = m.id))) THEN
    RAISE EXCEPTION 'can only invite into own cities';
  END IF;
  INSERT INTO invitations (token_hash, tier, zones, cities, created_by)
  VALUES (digest(token, 'sha256'), p_tier, p_zones, p_cities, m.id) RETURNING id INTO inv;
  INSERT INTO vouches VALUES (inv, m.id);
  RETURN token;
END $$;

-- A second member vouches for an invitation (by token, which the inviter shares with them).
CREATE FUNCTION app.vouch(p_token text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, public AS $$
DECLARE m app.members := app.me(); inv app.invitations;
BEGIN
  SELECT * INTO inv FROM invitations WHERE token_hash = digest(p_token, 'sha256');
  IF NOT FOUND OR inv.used_by IS NOT NULL OR inv.expires_at < now() THEN RAISE EXCEPTION 'invalid invitation'; END IF;
  IF m.tier < 2 OR m.tier < inv.tier THEN RAISE EXCEPTION 'not allowed to vouch at this tier'; END IF;
  INSERT INTO vouches VALUES (inv.id, m.id) ON CONFLICT DO NOTHING;
END $$;

-- Redeems an invitation. Tier 1 needs no vouches; higher tiers need the required number.
-- Called without app.member_id: this is how a new member is created.
CREATE FUNCTION app.redeem(p_token text, p_pseudonym text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, public AS $$
DECLARE inv app.invitations; vouchers uuid[]; new_id uuid;
BEGIN
  SELECT * INTO inv FROM invitations WHERE token_hash = digest(p_token, 'sha256') FOR UPDATE;
  IF NOT FOUND OR inv.used_by IS NOT NULL OR inv.expires_at < now() THEN RAISE EXCEPTION 'invalid invitation'; END IF;
  SELECT array_agg(v.member_id) INTO vouchers
    FROM vouches v JOIN members mm ON mm.id = v.member_id
   WHERE v.invitation_id = inv.id AND mm.revoked_at IS NULL;
  IF inv.tier >= 2 AND coalesce(cardinality(vouchers), 0) < setting('vouches_required') THEN
    RAISE EXCEPTION 'needs % vouches', setting('vouches_required');
  END IF;
  INSERT INTO members (pseudonym, tier, invited_by) VALUES (p_pseudonym, inv.tier, coalesce(vouchers, '{}'))
  RETURNING id INTO new_id;
  INSERT INTO member_zones SELECT new_id, z FROM unnest(inv.zones) z;
  INSERT INTO member_cities SELECT new_id, c FROM unnest(inv.cities) c;
  UPDATE invitations SET used_by = new_id WHERE id = inv.id;
  RETURN new_id;
END $$;

-- Anyone may register as tier 1 under a pseudonym (the API rate-limits sign-ups).
CREATE FUNCTION app.register(p_pseudonym text) RETURNS uuid
LANGUAGE sql SECURITY DEFINER SET search_path = app, public AS $$
  INSERT INTO members (pseudonym, tier) VALUES (p_pseudonym, 1) RETURNING id
$$;

-- Operator only (not granted to the API): creates the first coordinator of a city.
CREATE FUNCTION app.bootstrap_coordinator(p_pseudonym text, p_cities text[]) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, public AS $$
DECLARE new_id uuid;
BEGIN
  INSERT INTO members (pseudonym, tier) VALUES (p_pseudonym, 3) RETURNING id INTO new_id;
  INSERT INTO member_cities SELECT new_id, c FROM unnest(p_cities) c;
  RETURN new_id;
END $$;

-- A coordinator revokes a member and everyone they brought in, recursively.
CREATE FUNCTION app.revoke_branch(p_member uuid) RETURNS int
LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, public AS $$
DECLARE m app.members := app.me(); n int;
BEGIN
  IF m.tier < 3 THEN RAISE EXCEPTION 'only coordinators can revoke'; END IF;
  WITH RECURSIVE branch(id) AS (
    SELECT p_member
    UNION
    SELECT mm.id FROM members mm JOIN branch b ON b.id = ANY (mm.invited_by)
  )
  UPDATE members SET revoked_at = now() WHERE id IN (SELECT id FROM branch) AND revoked_at IS NULL;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;

-- ---------------------------------------------------------------- cases

CREATE FUNCTION app.can_see_exact(m app.members, c app.cases) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = app, public AS $$
  SELECT c.created_by = m.id
      OR (m.tier = 2 AND EXISTS (SELECT 1 FROM member_zones WHERE member_id = m.id AND zone_id = c.zone_id))
      OR (m.tier = 3 AND EXISTS (SELECT 1 FROM member_cities WHERE member_id = m.id
                                  AND city = split_part(c.zone_id, ':', 1)))
$$;

CREATE FUNCTION app.add_case(p_zone text, p_species text, p_lat double precision, p_lon double precision)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, public AS $$
DECLARE m app.members := app.me(); new_id uuid; today_count int;
BEGIN
  IF p_lat NOT BETWEEN 41.0 AND 43.7 OR p_lon NOT BETWEEN 39.9 AND 46.8 THEN
    RAISE EXCEPTION 'point outside Georgia';
  END IF;
  IF m.tier = 1 THEN
    SELECT count(*) INTO today_count FROM cases WHERE created_by = m.id AND created_on = current_date;
    IF today_count >= setting('new_member_cases_per_day') THEN RAISE EXCEPTION 'daily limit reached'; END IF;
  END IF;
  INSERT INTO cases (zone_id, species, created_by, exact_point)
  VALUES (p_zone, p_species, m.id,
          pgp_sym_encrypt(round(p_lat::numeric, 5) || ',' || round(p_lon::numeric, 5), app.point_key()))
  RETURNING id INTO new_id;
  RETURN new_id;
END $$;

-- Cases the member may list: zone-level fields only, never the point.
CREATE FUNCTION app.list_cases() RETURNS TABLE (id uuid, zone_id text, species text, status text,
                                                created_on date, mine boolean, can_see_point boolean)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = app, public AS $$
DECLARE m app.members := app.me();  -- fails for anonymous or revoked sessions, even with no cases
BEGIN
  RETURN QUERY
  SELECT c.id, c.zone_id, c.species, c.status, c.created_on, c.created_by = m.id,
         c.exact_point IS NOT NULL AND app.can_see_exact(m, c)
    FROM cases c
   WHERE app.can_see_exact(m, c) OR (m.tier = 1 AND c.approved)
   ORDER BY c.created_on DESC;
END $$;

-- Returns the exact point of a case, if allowed. Logs every read, enforces a rate limit and
-- raises an alert when one member reads many cases of one zone within an hour.
CREATE FUNCTION app.case_point(p_case uuid) RETURNS TABLE (lat double precision, lon double precision)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, public AS $$
DECLARE m app.members := app.me(); c app.cases; recent int; zone_reads int; plain text;
BEGIN
  SELECT * INTO c FROM cases WHERE id = p_case;
  IF NOT FOUND OR NOT app.can_see_exact(m, c) THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF c.exact_point IS NULL THEN RAISE EXCEPTION 'point no longer kept'; END IF;
  SELECT count(*) INTO recent FROM view_log WHERE member_id = m.id AND viewed_at > now() - interval '1 hour';
  IF recent >= setting('views_per_hour') THEN
    -- No exception here: it would roll back the alert. The caller gets no rows.
    INSERT INTO alerts (member_id, reason) VALUES (m.id, 'rate limit reached');
    RAISE WARNING 'too many reads, try later';
    RETURN;
  END IF;
  INSERT INTO view_log (member_id, case_id) VALUES (m.id, c.id);
  SELECT count(DISTINCT v.case_id) INTO zone_reads
    FROM view_log v JOIN cases cc ON cc.id = v.case_id
   WHERE v.member_id = m.id AND cc.zone_id = c.zone_id AND v.viewed_at > now() - interval '1 hour';
  IF zone_reads = setting('alert_views_per_hour') THEN
    INSERT INTO alerts (member_id, reason) VALUES (m.id, 'bulk reading of zone ' || c.zone_id);
  END IF;
  plain := pgp_sym_decrypt(c.exact_point, app.point_key());
  RETURN QUERY SELECT split_part(plain, ',', 1)::double precision, split_part(plain, ',', 2)::double precision;
END $$;

-- Another member confirms a case; T3 approves it for the public layer.
CREATE FUNCTION app.confirm_case(p_case uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, public AS $$
DECLARE m app.members := app.me(); c app.cases;
BEGIN
  SELECT * INTO c FROM cases WHERE id = p_case;
  IF NOT FOUND OR c.created_by = m.id OR NOT app.can_see_exact(m, c) THEN RAISE EXCEPTION 'not allowed'; END IF;
  UPDATE cases SET confirmations = confirmations + 1,
                   approved = approved OR (m.tier = 3)
   WHERE id = p_case;
END $$;

CREATE FUNCTION app.close_case(p_case uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, public AS $$
DECLARE m app.members := app.me(); c app.cases;
BEGIN
  SELECT * INTO c FROM cases WHERE id = p_case;
  IF NOT FOUND OR NOT app.can_see_exact(m, c) OR (m.tier = 1 AND c.created_by <> m.id) THEN
    RAISE EXCEPTION 'not allowed';
  END IF;
  UPDATE cases SET status = 'closed', closed_on = current_date WHERE id = p_case;
END $$;

-- Maintenance (run daily by the operator, not by the API): forget exact points of cases
-- closed longer than the retention period, and old view logs.
CREATE FUNCTION app.forget_old_points(p_today date DEFAULT current_date) RETURNS int
LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, public AS $$
DECLARE n int;
BEGIN
  UPDATE cases SET exact_point = NULL
   WHERE status = 'closed' AND exact_point IS NOT NULL
     AND closed_on <= p_today - setting('retention_days');
  GET DIAGNOSTICS n = ROW_COUNT;
  DELETE FROM view_log WHERE viewed_at < p_today - 180;
  RETURN n;
END $$;

-- ---------------------------------------------------------------- public layer (T0)

-- Counts per zone of approved and confirmed cases opened before the delay; zones below
-- the threshold are merged into their city, cities below the threshold are omitted.
CREATE FUNCTION app.public_counts(p_today date DEFAULT current_date)
RETURNS TABLE (zone_id text, cases bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = app, public AS $$
  WITH eligible AS (
    SELECT zone_id FROM cases
     WHERE approved AND confirmations >= setting('confirmations_required')
       AND created_on <= p_today - setting('public_delay_days')
  ), per_zone AS (
    SELECT zone_id, count(*) n FROM eligible GROUP BY zone_id
  ), merged AS (
    SELECT CASE WHEN n >= setting('public_threshold') THEN zone_id
                ELSE split_part(zone_id, ':', 1) || ':*' END AS zone_id, n
      FROM per_zone
  ), summed AS (
    SELECT zone_id, sum(n)::bigint AS cases FROM merged GROUP BY zone_id
  )
  SELECT zone_id, cases FROM summed
   WHERE cases >= setting('public_threshold')
   ORDER BY zone_id
$$;

-- The API may call these and nothing else.
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA app FROM PUBLIC;
GRANT EXECUTE ON FUNCTION
  app.me(), app.register(text), app.create_invitation(int, text[], text[]), app.vouch(text), app.redeem(text, text),
  app.revoke_branch(uuid), app.add_case(text, text, double precision, double precision), app.list_cases(),
  app.case_point(uuid), app.confirm_case(uuid), app.close_case(uuid), app.public_counts(date)
TO straylink_api;
