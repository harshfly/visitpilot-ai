CREATE TABLE IF NOT EXISTS customers (
 id text PRIMARY KEY, name text NOT NULL, phone text UNIQUE NOT NULL,
 language text NOT NULL CHECK(language IN ('hi','en','mixed')),
 do_not_call boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS technicians (id text PRIMARY KEY, name text NOT NULL);
CREATE TABLE IF NOT EXISTS visits (
 id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customers,
 visit_date date NOT NULL, appliance text NOT NULL,
 status text NOT NULL CHECK(status IN ('booked','confirmed','cancelled','needs_reschedule','pending_human')),
 problem text, landmark text, version integer NOT NULL DEFAULT 0,
 UNIQUE(id,visit_date)
);
CREATE TABLE IF NOT EXISTS schedule (
 id text PRIMARY KEY, visit_id text NOT NULL, technician_id text NOT NULL REFERENCES technicians,
 visit_date date NOT NULL, slot text NOT NULL CHECK(slot IN ('S1','S2','S3','S4')),
 status text NOT NULL CHECK(status IN ('held','confirmed','released')), reason text NOT NULL,
 FOREIGN KEY(visit_id,visit_date) REFERENCES visits(id,visit_date)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_booking_per_slot
 ON schedule(technician_id, visit_date, slot) WHERE status IN ('held','confirmed');
CREATE UNIQUE INDEX IF NOT EXISTS one_slot_per_visit
 ON schedule(visit_id) WHERE status IN ('held','confirmed');
CREATE TABLE IF NOT EXISTS waiting_list (
 id text PRIMARY KEY, customer_id text UNIQUE NOT NULL REFERENCES customers,
 priority integer NOT NULL, appliance text NOT NULL, landmark text NOT NULL,
 acceptable_slots text[] NOT NULL CHECK(acceptable_slots <@ ARRAY['S1','S2','S3','S4']::text[]), status text NOT NULL CHECK(status IN ('waiting','booked'))
);
CREATE TABLE IF NOT EXISTS call_responses (
 id text PRIMARY KEY, run_id text NOT NULL, customer_id text NOT NULL REFERENCES customers,
 visit_id text REFERENCES visits, attempt integer NOT NULL, key_pressed text,
 outcome text NOT NULL CHECK(outcome IN
 ('confirm','cancel','reschedule','wrong_key','no_answer','accepted','declined')),
 created_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS handoffs (
 id text PRIMARY KEY, run_id text NOT NULL, visit_id text NOT NULL REFERENCES visits,
 priority text NOT NULL CHECK(priority IN ('normal','urgent')), reason text NOT NULL,
 created_at timestamptz NOT NULL, resolution text, resolved_at timestamptz
);
