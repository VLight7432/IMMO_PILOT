-- The FastAPI service is the only supported data access path. Keep the
-- browser-facing Data API closed until Supabase Auth-backed tenant policies
-- are introduced and tested.
revoke all on all tables in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;