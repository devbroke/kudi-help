-- Zones: every city as a whole, plus districts where the bot offers them (data/labels.yaml).
INSERT INTO app.zones (id) VALUES
  ('tbilisi:*'), ('batumi:*'), ('kutaisi:*'), ('zugdidi:*'), ('rustavi:*'), ('gori:*'),
  ('tbilisi:mtatsminda'), ('tbilisi:vake'), ('tbilisi:saburtalo'), ('tbilisi:krtsanisi'), ('tbilisi:isani'),
  ('tbilisi:samgori'), ('tbilisi:chughureti'), ('tbilisi:didube'), ('tbilisi:nadzaladevi'), ('tbilisi:gldani')
ON CONFLICT DO NOTHING;
