-- 02_build_graph.sql : build the knowledge graph from the normalized tables.
-- The graph is two plain tables: kg_node (things) and kg_edge (relationships).
-- Node and relation types follow ontology/ontology.md.

DROP TABLE IF EXISTS kg_edge, kg_node;

CREATE TABLE kg_node (
    node_id    text PRIMARY KEY,
    node_type  text NOT NULL,      -- State, District, Tehsil, Village, Parcel, Khasra, Owner, Road, ...
    label      text NOT NULL,      -- human-readable name for pictures and answers
    properties jsonb NOT NULL DEFAULT '{}'
);

CREATE TABLE kg_edge (
    edge_id    serial PRIMARY KEY,
    source_id  text NOT NULL REFERENCES kg_node,
    relation   text NOT NULL,      -- owned_by, has_khasra, located_in, near, has_climate_observation, ...
    target_id  text NOT NULL REFERENCES kg_node,
    properties jsonb NOT NULL DEFAULT '{}',
    UNIQUE (source_id, relation, target_id)
);

-- ---------------- Nodes ----------------
INSERT INTO kg_node
SELECT 'STATE_' || state_code, 'State', name || ' (' || state_code || ')', jsonb_build_object('code', state_code)
FROM state;

INSERT INTO kg_node
SELECT 'DISTRICT_' || district_code, 'District', name || ' (' || district_code || ')',
       jsonb_build_object('code', district_code, 'name_hi', name_hi)
FROM district;

INSERT INTO kg_node
SELECT 'TEHSIL_' || tehsil_code, 'Tehsil', name || ' Tehsil (' || tehsil_code || ')',
       jsonb_build_object('code', tehsil_code, 'name_hi', name_hi)
FROM tehsil;

INSERT INTO kg_node
SELECT 'VILLAGE_' || village_code, 'Village', 'Village ' || name || ' (' || village_code || ')',
       jsonb_build_object('code', village_code, 'name_hi', name_hi, 'pargana', pargana,
                          'census_area_ha', census_area_ha)
FROM village;

INSERT INTO kg_node
SELECT parcel_id, 'Parcel', 'Parcel ' || parcel_id,
       jsonb_build_object('area', area, 'area_unit', area_unit, 'khata_no', khata_no,
                          'latitude', latitude, 'longitude', longitude,
                          'geometry_status', geometry_status)
FROM parcel;

INSERT INTO kg_node
SELECT 'KHASRA_' || village_code || '_' || khasra_no, 'Khasra', 'Khasra ' || khasra_no,
       jsonb_build_object('khasra_no', khasra_no, 'bhulekh_unique_code', bhulekh_unique_code)
FROM parcel;

INSERT INTO kg_node
SELECT owner_id, 'Owner', coalesce(owner_name_latin, owner_name),
       jsonb_build_object('owner_name', owner_name, 'owner_name_latin', owner_name_latin,
                          'owner_type', owner_type, 'is_minor', is_minor, 'age_years', age_years)
FROM owner;

-- Only assets we could actually locate become nodes (the unnamed 'Mataur Canal' stays 'unknown')
INSERT INTO kg_node
SELECT asset_id, asset_type,
       name || CASE WHEN alt_name IS NOT NULL THEN ' (alias: ' || alt_name || ')' ELSE '' END,
       jsonb_build_object('name', name, 'alt_name', alt_name, 'osm_ids', osm_ids, 'status', status)
FROM infrastructure
WHERE geom_wkt IS NOT NULL;

-- One node per source per month; the 31 daily rows stay in climate_observation
INSERT INTO kg_node
SELECT 'NASA_POWER_' || to_char(min(observation_date), 'YYYY_MM'), 'ClimateObservation',
       'NASA POWER ' || to_char(min(observation_date), 'Mon YYYY'),
       jsonb_build_object('source', source,
                          'days', count(*),
                          'temp_c_mean', round(avg(temp_c), 2),
                          'temp_c_min', min(temp_c), 'temp_c_max', max(temp_c),
                          'precip_mm_total', round(sum(precip_mm), 2),
                          'rainy_days', count(*) FILTER (WHERE precip_mm > 0),
                          'solar_kwh_m2_mean', round(avg(solar_kwh_m2), 3),
                          'missing_values', count(*) FILTER (WHERE temp_c IS NULL OR precip_mm IS NULL
                                                              OR solar_kwh_m2 IS NULL))
FROM climate_observation
GROUP BY source, date_trunc('month', observation_date);

-- ---------------- Edges ----------------
INSERT INTO kg_edge (source_id, relation, target_id, properties)
SELECT parcel_id, 'owned_by', owner_id,
       jsonb_build_object('share', share_raw, 'share_fraction', round(share_fraction, 4), 'area_ha', area_ha)
FROM parcel_owner;

INSERT INTO kg_edge (source_id, relation, target_id)
SELECT parcel_id, 'has_khasra', 'KHASRA_' || village_code || '_' || khasra_no FROM parcel;

INSERT INTO kg_edge (source_id, relation, target_id)
SELECT parcel_id, 'located_in', 'VILLAGE_' || village_code FROM parcel
UNION ALL SELECT 'VILLAGE_' || village_code, 'located_in', 'TEHSIL_' || tehsil_code FROM village
UNION ALL SELECT 'TEHSIL_' || tehsil_code, 'located_in', 'DISTRICT_' || district_code FROM tehsil
UNION ALL SELECT 'DISTRICT_' || district_code, 'located_in', 'STATE_' || state_code FROM district;

INSERT INTO kg_edge (source_id, relation, target_id, properties)
SELECT parcel_id, 'near', asset_id, jsonb_build_object('distance_m', distance_m)
FROM parcel_near_infrastructure;

INSERT INTO kg_edge (source_id, relation, target_id, properties)
SELECT DISTINCT c.parcel_id, 'has_climate_observation', n.node_id, '{}'::jsonb
FROM climate_observation c
JOIN kg_node n ON n.node_id = 'NASA_POWER_' || to_char(c.observation_date, 'YYYY_MM');

INSERT INTO kg_edge (source_id, relation, target_id)
SELECT guardian_owner_id, 'guardian_of', owner_id FROM owner WHERE guardian_owner_id IS NOT NULL;

INSERT INTO kg_edge (source_id, relation, target_id)
SELECT owner_id, 'resides_in', 'VILLAGE_' || residence_village_code
FROM owner WHERE residence_village_code IS NOT NULL;
