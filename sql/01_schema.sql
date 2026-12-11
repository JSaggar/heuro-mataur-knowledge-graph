-- 01_schema.sql : canonical data model for the Mataur parcel.
-- One table per real-world concept (place, parcel, owner, infrastructure, climate),
-- linked by keys, plus a provenance table that says where every value came from.
--
-- Spatial note: PostGIS could not be installed on the build laptop (Windows Smart App Control
-- blocks the unsigned OSGeo installer). We use PostgreSQL's own signed extensions instead:
--   cube + earthdistance  -> great-circle distances in metres, inside SQL
--   geom_wkt text column   -> the shape in standard WKT, ready for ST_GeomFromText() under PostGIS

CREATE EXTENSION IF NOT EXISTS cube;
CREATE EXTENSION IF NOT EXISTS earthdistance;

DROP VIEW  IF EXISTS parcel_near_infrastructure CASCADE;
DROP TABLE IF EXISTS kg_edge, kg_node, provenance, climate_observation, infrastructure_vertex,
                     infrastructure, parcel_owner, owner, parcel, village, tehsil, district, state CASCADE;

-- ---------- Administrative hierarchy (codes are text: leading zeros matter, e.g. 00732) ----------
CREATE TABLE state (
    state_code   text PRIMARY KEY,           -- '09' = Uttar Pradesh
    name         text NOT NULL,
    name_hi      text
);

CREATE TABLE district (
    district_code text PRIMARY KEY,          -- '138' = Meerut (Bhulekh/LGD code, not list serial no.)
    name          text NOT NULL,
    name_hi       text,
    state_code    text NOT NULL REFERENCES state
);

CREATE TABLE tehsil (
    tehsil_code   text PRIMARY KEY,          -- '00732' = Sardhana
    name          text NOT NULL,
    name_hi       text,
    district_code text NOT NULL REFERENCES district
);

CREATE TABLE village (
    village_code   text PRIMARY KEY,         -- '118661' = Mataur
    name           text NOT NULL,
    name_hi        text,
    pargana        text,
    tehsil_code    text NOT NULL REFERENCES tehsil,
    census_area_ha numeric
);

-- ---------- Land record ----------
CREATE TABLE parcel (
    parcel_id           text PRIMARY KEY,    -- 'P_118661_798'
    khasra_no           text NOT NULL,       -- plot (gata) number, text: may look like '798/1'
    khata_no            text,                -- account number on the khatauni
    bhulekh_unique_code text UNIQUE,         -- '1186610798000012'
    village_code        text NOT NULL REFERENCES village,
    area                numeric NOT NULL,    -- in area_unit
    area_unit           text NOT NULL CHECK (area_unit = 'hectare'),
    area_sq_m           numeric,
    land_category       text,
    fasli_year          int,
    land_revenue_inr    numeric,
    latitude            double precision,    -- WGS84
    longitude           double precision,
    geometry_status     text CHECK (geometry_status IN ('verified', 'estimated', 'unknown')),
    geometry_note       text,
    UNIQUE (village_code, khasra_no)
);

CREATE TABLE owner (
    owner_id               text PRIMARY KEY,
    line_no                int,
    owner_type             text NOT NULL,    -- 'individual' (no companies/trusts on this plot)
    honorific              text,             -- 'Smt' pulled out of the name
    owner_name             text NOT NULL,    -- as recorded, Devanagari
    owner_name_script      text NOT NULL,    -- 'Devanagari'
    owner_name_latin       text,             -- approximate transliteration
    relation_type          text,             -- daughter_of / child_or_spouse_of
    relation_name          text,             -- father or husband, Devanagari
    relation_name_latin    text,
    is_minor               boolean NOT NULL DEFAULT false,
    age_years              int,
    guardian_name          text,
    guardian_name_latin    text,
    guardian_owner_id      text REFERENCES owner,  -- set when the guardian also co-owns
    residence_raw          text,
    residence_village_code text REFERENCES village,
    owner_raw              text NOT NULL     -- the full original line, untouched
);

-- Many owners per parcel (and, in general, many parcels per owner) -> link table with the share
CREATE TABLE parcel_owner (
    parcel_id      text REFERENCES parcel,
    owner_id       text REFERENCES owner,
    share_raw      text,                     -- '62/250' as printed
    share_num      int  NOT NULL,
    share_den      int  NOT NULL CHECK (share_den > 0),
    share_fraction numeric NOT NULL,
    area_ha        numeric,
    area_sq_m      numeric,
    PRIMARY KEY (parcel_id, owner_id)
);

-- ---------- Infrastructure (OpenStreetMap) ----------
CREATE TABLE infrastructure (
    asset_id           text PRIMARY KEY,
    asset_type         text NOT NULL,        -- Road / RailwayStation / RailwayLine / WaterBody / PowerSubstation
    name               text NOT NULL,        -- canonical name, e.g. 'NH-334'
    alt_name           text,                 -- alias, e.g. 'NH-58'
    osm_ref_raw        text,
    osm_name_raw       text,
    osm_ids            text,                 -- every OSM piece merged into this asset
    osm_piece_count    int,
    distance_km_python numeric,              -- cross-check from normalize.py (point-to-segment)
    attributes         text,
    status             text,                 -- 'verified (OSM)' or 'unknown: ...'
    geom_wkt           text                  -- WGS84 shape as WKT
);

-- Every coordinate of every asset, so SQL can measure distances without PostGIS
CREATE TABLE infrastructure_vertex (
    asset_id  text REFERENCES infrastructure,
    seq       int,
    latitude  double precision NOT NULL,
    longitude double precision NOT NULL,
    PRIMARY KEY (asset_id, seq)
);

-- ---------- Climate / Earth observation ----------
CREATE TABLE climate_observation (
    observation_id   text PRIMARY KEY,
    parcel_id        text NOT NULL REFERENCES parcel,
    source           text NOT NULL,
    observation_date date NOT NULL,
    temp_c           numeric,                -- NULL = missing (NASA -999)
    precip_mm        numeric,
    solar_mj_m2      numeric,
    solar_kwh_m2     numeric,
    land_cover       text,                   -- not acquired (AppEEARS needs Earthdata login)
    ndvi             numeric,
    UNIQUE (parcel_id, source, observation_date)
);

-- ---------- Provenance: where each value came from and how it changed ----------
CREATE TABLE provenance (
    provenance_id    serial PRIMARY KEY,
    entity           text NOT NULL,
    entity_id        text,
    field            text,
    source           text NOT NULL,
    source_url       text,
    access_date      timestamptz,
    original_value   text,
    normalized_value text,
    rule             text
);

-- ---------- Distance from the parcel to each asset, computed in SQL ----------
-- earth_distance() = great-circle metres; we take the closest vertex of each asset.
CREATE VIEW parcel_near_infrastructure AS
SELECT p.parcel_id,
       i.asset_id,
       i.asset_type,
       i.name,
       i.alt_name,
       round(min(earth_distance(ll_to_earth(p.latitude, p.longitude),
                                ll_to_earth(v.latitude, v.longitude)))::numeric) AS distance_m,
       i.distance_km_python
FROM parcel p
CROSS JOIN infrastructure i
JOIN infrastructure_vertex v ON v.asset_id = i.asset_id
GROUP BY p.parcel_id, i.asset_id, i.asset_type, i.name, i.alt_name, i.distance_km_python;
