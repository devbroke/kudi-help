-- Sign-in without email or phone: each member gets a random access key, shown once.
-- Only its SHA-256 hash is stored. Losing the key means asking a coordinator for a new invitation.

ALTER TABLE app.members ADD COLUMN key_hash bytea UNIQUE;

CREATE FUNCTION app.issue_key(p_member uuid) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, public AS $$
DECLARE k text := 'sl-' || encode(gen_random_bytes(20), 'hex');
BEGIN
  UPDATE members SET key_hash = digest(k, 'sha256') WHERE id = p_member;
  RETURN k;
END $$;

CREATE FUNCTION app.register_with_key(p_pseudonym text, OUT member_id uuid, OUT access_key text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, public AS $$
BEGIN
  member_id := app.register(p_pseudonym);
  access_key := app.issue_key(member_id);
END $$;

CREATE FUNCTION app.redeem_with_key(p_token text, p_pseudonym text, OUT member_id uuid, OUT access_key text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, public AS $$
BEGIN
  member_id := app.redeem(p_token, p_pseudonym);
  access_key := app.issue_key(member_id);
END $$;

-- Returns the member for a key, or NULL. Revoked members cannot sign in.
CREATE FUNCTION app.login(p_key text) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = app, public AS $$
  SELECT id FROM members WHERE key_hash = digest(p_key, 'sha256') AND revoked_at IS NULL
$$;

-- What the member's own screen needs: tier, zones, cities.
CREATE FUNCTION app.my_profile() RETURNS TABLE (pseudonym text, tier smallint, zones text[], cities text[])
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = app, public AS $$
DECLARE m app.members := app.me();
BEGIN
  RETURN QUERY SELECT m.pseudonym, m.tier,
    coalesce((SELECT array_agg(zone_id ORDER BY zone_id) FROM member_zones WHERE member_id = m.id), '{}'),
    coalesce((SELECT array_agg(city ORDER BY city) FROM member_cities WHERE member_id = m.id), '{}');
END $$;

CREATE FUNCTION app.list_zones() RETURNS SETOF text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = app, public AS $$
  SELECT id FROM zones ORDER BY id
$$;

-- Coordinators review alerts in their cities.
CREATE FUNCTION app.my_alerts() RETURNS TABLE (pseudonym text, reason text, raised_at timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = app, public AS $$
DECLARE m app.members := app.me();
BEGIN
  IF m.tier < 3 THEN RAISE EXCEPTION 'only coordinators' USING ERRCODE = '42501'; END IF;
  RETURN QUERY
  SELECT mm.pseudonym, a.reason, a.raised_at
    FROM alerts a JOIN members mm ON mm.id = a.member_id
   WHERE EXISTS (SELECT 1 FROM member_zones z JOIN member_cities c ON c.city = split_part(z.zone_id, ':', 1)
                  WHERE z.member_id = a.member_id AND c.member_id = m.id)
      OR EXISTS (SELECT 1 FROM member_cities c1 JOIN member_cities c2 ON c1.city = c2.city
                  WHERE c1.member_id = a.member_id AND c2.member_id = m.id)
   ORDER BY a.raised_at DESC
   LIMIT 200;
END $$;

REVOKE ALL ON FUNCTION app.issue_key(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION app.register_with_key(text), app.redeem_with_key(text, text), app.login(text),
  app.my_profile(), app.list_zones(), app.my_alerts() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION
  app.register_with_key(text), app.redeem_with_key(text, text), app.login(text),
  app.my_profile(), app.list_zones(), app.my_alerts()
TO straylink_api;
