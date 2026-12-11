# Ontology: Mataur land / infrastructure / climate

The ontology is the **schema**: which kinds of things exist and how they can relate.
The knowledge graph is the **instances**: the actual parcel, people, roads and so on, built from the database (`sql/02_build_graph.sql` → `kg_node`, `kg_edge`).
The machine-readable version is `ontology.ttl` (RDF/Turtle).

## Classes (node types)

| Class | Meaning | Key properties | Example instance |
|---|---|---|---|
| `State` | Indian state | code | Uttar Pradesh (09) |
| `District` | District within a state | code, name_hi | Meerut (138) |
| `Tehsil` | Revenue sub-division of a district | code | Sardhana (00732) |
| `Village` | Revenue village (mauza) | code, pargana, census_area_ha | Mataur (118661) |
| `Parcel` | One land parcel as recorded on the khatauni | area, area_unit, khata_no, lat/lon, geometry_status | P_118661_798 |
| `Khasra` | The plot (gata) number that identifies the parcel inside its village | khasra_no, bhulekh_unique_code | Khasra 798 |
| `Owner` | A person (or body) holding a share of a parcel | owner_name (Devanagari), owner_name_latin, owner_type, is_minor | Virendra Kumar Chauhan |
| `Infrastructure` (abstract) | A mapped physical feature | name, alt_name, osm_ids, status | — |
| ↳ `Road` | Highway / major road | ref | NH-334 (alias NH-58) |
| ↳ `RailwayLine` | Railway track | | Eastern Dedicated Freight Corridor |
| ↳ `RailwayStation` | Station | station code | Daurala (DRLA) |
| ↳ `WaterBody` | River, canal, drain | | Kali Nadi; nearest unnamed canal |
| ↳ `PowerSubstation` | Electrical substation | voltage | Mataur substation |
| `ClimateObservation` | Climate measurements for a place and period | source, temp, rain, solar | NASA POWER Oct 2026 |
| `SatelliteImage` | Earth-observation product (NDVI, land cover) | | *defined but not populated: AppEEARS/GIBS not acquired* |

## Relations (edge types)

| Relation | From → To | Properties | Meaning |
|---|---|---|---|
| `owned_by` | Parcel → Owner | share, share_fraction, area_ha | owner holds this share of the parcel |
| `has_khasra` | Parcel → Khasra | | the parcel's plot identifier |
| `located_in` | Parcel → Village → Tehsil → District → State | | administrative containment |
| `near` | Parcel → Infrastructure | distance_m | mapped feature and its straight-line distance |
| `has_climate_observation` | Parcel → ClimateObservation | | climate data for the parcel's coordinates |
| `observed_in` | Parcel → SatelliteImage | | *defined, not populated* |
| `guardian_of` | Owner → Owner | | an adult owner acts as guardian of a minor owner |
| `resides_in` | Owner → Village | | residence as written on the khatauni |

## Design notes
- **Parcel and Khasra are separate.** The khasra is an identifier, and the parcel is the land with its area and owners. If a plot is split (for example 798 → 798/1, 798/2), there will be new khasras and parcels, and the old ones stay in history.
- **Ownership is an edge that carries data.** The share sits on the `owned_by` edge, not on the owner, because the same person can hold different shares in different parcels.
- **Climate is one node per source per month.** The 31 daily readings stay in the `climate_observation` table, so the graph stays small, and the node carries the monthly summary.
- **Every node keeps its official code** (state 09, district 138, tehsil 00732, village 118661) so it can be joined back to government data.
