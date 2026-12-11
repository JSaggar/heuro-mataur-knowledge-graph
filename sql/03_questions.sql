-- 03_questions.sql : the six questions from the Heuro brief, answered from the database.
-- scripts/answer_questions.py runs each block (split on the '-- Q' markers) and writes outputs/answers.md.
-- Selected parcel: P_118661_798 (Khasra 798, Mataur).

-- Q1: Who owns the selected parcel/khasra according to the source data?
SELECT o.owner_id,
       o.owner_name                         AS owner_name_devanagari,
       o.owner_name_latin,
       coalesce(o.honorific, '')            AS honorific,
       o.relation_name_latin                AS father_or_husband,
       CASE WHEN o.is_minor THEN 'minor, age ' || o.age_years || ', guardian ' || o.guardian_name_latin
            ELSE '' END                     AS note,
       po.share_raw                         AS share,
       round(po.share_fraction * 100, 2)    AS share_pct,
       po.area_ha
FROM parcel_owner po
JOIN owner o USING (owner_id)
WHERE po.parcel_id = 'P_118661_798'
ORDER BY o.line_no;

-- Q2: What is its recorded area and normalized unit?
SELECT p.parcel_id, p.khasra_no, p.khata_no, p.bhulekh_unique_code,
       pr.original_value AS recorded_area_raw,
       p.area, p.area_unit, p.area_sq_m,
       (SELECT sum(area_ha) FROM parcel_owner WHERE parcel_id = p.parcel_id) AS sum_of_owner_shares_ha
FROM parcel p
JOIN provenance pr ON pr.entity = 'parcel' AND pr.entity_id = p.parcel_id AND pr.field = 'area'
WHERE p.parcel_id = 'P_118661_798';

-- Q3: Which village, tehsil, and district does it belong to (with official codes)?
SELECT v.name AS village, v.name_hi AS village_hi, v.village_code,
       t.name AS tehsil, t.tehsil_code,
       d.name AS district, d.district_code,
       s.name AS state, s.state_code
FROM parcel p
JOIN village  v USING (village_code)
JOIN tehsil   t USING (tehsil_code)
JOIN district d USING (district_code)
JOIN state    s USING (state_code)
WHERE p.parcel_id = 'P_118661_798';

-- Q4: What mapped infrastructure (roads, rail, canals) is nearby, and at what approximate distance?
SELECT n.asset_type, n.name, coalesce(n.alt_name, '') AS alt_name,
       n.distance_m                     AS distance_m_sql,
       round(n.distance_km_python * 1000) AS distance_m_python_check,
       'from parcel point (' || p.geometry_status || ')' AS measured_from,
       i.status
FROM parcel_near_infrastructure n
JOIN infrastructure i USING (asset_id)
JOIN parcel p USING (parcel_id)
WHERE n.parcel_id = 'P_118661_798'
UNION ALL
SELECT asset_type, name, coalesce(alt_name, ''), NULL, NULL, '', status
FROM infrastructure WHERE geom_wkt IS NULL
ORDER BY distance_m_sql NULLS LAST;

-- Q5: What are the recorded NASA climate / Earth-observation metrics for the parcel's coordinates?
SELECT source,
       min(observation_date)                         AS first_day,
       max(observation_date)                         AS last_day,
       count(*)                                      AS days,
       round(avg(temp_c), 2)                         AS temp_c_mean,
       min(temp_c)                                   AS temp_c_min,
       max(temp_c)                                   AS temp_c_max,
       round(sum(precip_mm), 2)                      AS precip_mm_total,
       count(*) FILTER (WHERE precip_mm > 0)         AS rainy_days,
       max(precip_mm)                                AS precip_mm_max_day,
       round(avg(solar_kwh_m2), 3)                   AS solar_kwh_m2_mean,
       count(*) FILTER (WHERE temp_c IS NULL OR precip_mm IS NULL OR solar_kwh_m2 IS NULL) AS days_with_missing,
       count(ndvi)                                   AS ndvi_values,
       count(land_cover)                             AS land_cover_values
FROM climate_observation
WHERE parcel_id = 'P_118661_798'
GROUP BY source;

-- Q6: Show the relationship graph for the selected parcel.
WITH RECURSIVE up AS (            -- follow located_in all the way to the state
    SELECT e.source_id, e.relation, e.target_id, e.properties, 1 AS depth
    FROM kg_edge e WHERE e.source_id = 'P_118661_798'
    UNION
    SELECT e.source_id, e.relation, e.target_id, e.properties, up.depth + 1
    FROM kg_edge e JOIN up ON e.source_id = up.target_id
    WHERE e.relation = 'located_in'
)
SELECT s.label AS source, up.relation, t.label AS target, t.node_type AS target_type,
       CASE WHEN up.properties = '{}'::jsonb THEN '' ELSE up.properties::text END AS properties
FROM up
JOIN kg_node s ON s.node_id = up.source_id
JOIN kg_node t ON t.node_id = up.target_id
UNION ALL
SELECT s.label, e.relation, t.label, t.node_type, ''
FROM kg_edge e
JOIN kg_node s ON s.node_id = e.source_id
JOIN kg_node t ON t.node_id = e.target_id
WHERE e.relation = 'guardian_of'
ORDER BY relation, target;
