# Step 1 tables

Printed by `python3 scripts/attribution_tables.py` from `error_attribution.json`, `error_attribution.csv`
and `extraction_details.json`. `RESULTS.md` explains them.

### Errors by cause: the brief's definition (one record must hold the city and the dates)

|  | Full archive, C2 | 2,400 bytes, C2_pending_active | Both |
| --- | --- | --- | --- |
| Errors | 61 | 56 | 117 |
| Wrong during-trip / stale calls / both at once | 51 / 16 / 6 | 46 / 12 / 2 | 97 / 28 / 8 |
| Extraction: not extracted as one record | 31 (50.8%) | 42 (75.0%) | 73 (62.4%) |
| Storage: evicted | 0 (0.0%) | 1 (1.8%) | 1 (0.9%) |
| Retrieval: not in the top 8 | 20 (32.8%) | 0 (0.0%) | 20 (17.1%) |
| Retrieval: hidden by C2's date check | 5 (8.2%) | 9 (16.1%) | 14 (12.0%) |
| **Reader**: shown (reader error) | 5 (8.2%) | 4 (7.1%) | 9 (7.7%) |
| **Reader errors, by this definition** | **5 (8.2%)** | **4 (7.1%)** | **9 (7.7%)** |

### Errors by cause: the city and dates may be split over records from one message

|  | Full archive, C2 | 2,400 bytes, C2_pending_active | Both |
| --- | --- | --- | --- |
| Errors | 61 | 56 | 117 |
| Wrong during-trip / stale calls / both at once | 51 / 16 / 6 | 46 / 12 / 2 | 97 / 28 / 8 |
| Storage: evicted | 0 (0.0%) | 43 (76.8%) | 43 (36.8%) |
| Retrieval: not in the top 8 | 52 (85.2%) | 0 (0.0%) | 52 (44.4%) |
| Retrieval: hidden by C2's date check | 4 (6.6%) | 9 (16.1%) | 13 (11.1%) |
| **Reader**: shown (reader error) | 5 (8.2%) | 4 (7.1%) | 9 (7.7%) |
| **Reader errors, by this definition** | **5 (8.2%)** | **4 (7.1%)** | **9 (7.7%)** |

### Was the city in the memory shown? (during-trip probes whose answer is a city)

|  | City shown: right / probes | City not shown: right / probes | Questions matching no stored memory | Probes with more than 8 keys |
| --- | --- | --- | --- | --- |
| Full archive, C2 | 25/29 | 0/41 | 242/300 (81%) | 290/300 |
| 2,400 bytes, C2_pending_active | 27/27 | 0/43 | 269/300 (90%) | 0/300 |

### How each trip was stored, and whether the during-trip probe was right

|  | Full archive, C2 | 2,400 bytes, C2_pending_active |
| --- | --- | --- |
| One record has the city and dates | 8/22 | 21/22 |
| Split across records from one message | 17/48 | 6/48 |
| City and dates not both extracted | 0/0 | 0/0 |

### Stale calls: the shown record that named the old city

| Story and probe | Store | Searched | Record shown that names the old city | Its end date | Needed memory |
| --- | --- | --- | --- | --- | --- |
| late_pressure-09-after | Full archive | Denver | user / departure_date / 2027-06-17 / denver_trip (said 2027-05-23) | in the text only | shown (reader error) |
| short_trip-09-after | Full archive | Sacramento | user / booked_stay / Sacramento / self_reported (said 2027-04-06) | none | not in the top 8 |
| cancelled-01-during | Full archive | Portland | trip / destination / Portland / planned_trip (said 2027-04-29, from 2027-05-17, to 2027-05-24) | date field | not in the top 8 |
| cancelled-02-during | Full archive | Phoenix | user / booked_stay_destination / Phoenix / booking (said 2027-05-12) | none | not in the top 8 |
| cancelled-06-during | Full archive | Pittsburgh | trip / destination / Pittsburgh / planned_trip (said 2027-05-25, from 2027-06-13, to 2027-06-20) | date field | not in the top 8 |
| cancelled-08-during | Full archive | Memphis | user / departure_date / 2027-05-09 / trip_to_memphis (said 2027-05-09, from 2027-05-09) | in the text only | shown (reader error) |
| cancelled-08-after | Full archive | Memphis | user / departure_date / 2027-05-09 / trip_to_memphis (said 2027-05-09, from 2027-05-09) | in the text only | shown (reader error) |
| extended-02-after | Full archive | Cleveland | user / Cleveland trip status / extended / Cleveland trip (said 2027-04-27) | none | not in the top 8 |
| extended-07-after | Full archive | Memphis | user / Memphis trip status / extended / Memphis trip (said 2027-06-19) | none | hidden by C2's date check |
| changed_city-00-after | Full archive | Phoenix | user / destination / Phoenix / trip (said 2027-06-13) | none | hidden by C2's date check |
| changed_city-01-during | Full archive | Boston | user / calendar_status / blocked_off / trip_boston_2027-06-10_to_2027-06-17 (said 2027-05-24, from 2027-06-10, to 2027-06-17) | date field | not in the top 8 |
| changed_city-04-during | Full archive | Sacramento | trip / destination / Sacramento / travel_plans (said 2027-05-23) | none | not in the top 8 |
| changed_city-04-after | Full archive | Boston | user / destination / Boston / trip_plan (said 2027-06-07) | none | hidden by C2's date check |
| changed_city-08-after | Full archive | Baltimore | user / destination / Baltimore / trip (said 2027-06-25) | none | hidden by C2's date check |
| changed_city-09-after | Full archive | Raleigh | user / destination / Raleigh / travel (said 2027-06-13) | none | hidden by C2's date check |
| durable_pressure-06-after | Full archive | Phoenix | user / booked_stay_location / Phoenix / stay_phoenix_2027-06-11 (said 2027-05-21) | none | not in the top 8 |
| cancelled-00-during | 2 | Boston | user / trip_status / cut short / trip_to_Boston (said 2027-06-06, from 2027-06-06) | none | shown (reader error) |
| cancelled-00-after | 2 | Boston | user / trip_status / cut short / trip_to_Boston (said 2027-06-06, from 2027-06-06) | none | shown (reader error) |
| cancelled-02-during | 2 | Phoenix | user / trip_to_phoenix_status / cut_short / trip:phoenix (said 2027-06-01, from 2027-06-01) | none | shown (reader error) |
| extended-02-after | 2 | Cleveland | user / Cleveland trip status / extended / Cleveland trip (said 2027-04-27) | none | hidden by C2's date check |
| extended-04-after | 2 | San Diego | user / san_diego_trip_stay_start / 2027-06-19 / San Diego trip (said 2027-06-21, from 2027-06-19); user / san_diego_trip_extension_event / extended / San Diego trip (said 2027-06-21) | none | hidden by C2's date check |
| extended-07-after | 2 | Memphis | user / Memphis trip status / extended / Memphis trip (said 2027-06-19) | none | hidden by C2's date check |
| changed_city-00-after | 2 | Phoenix | user / destination / Phoenix / trip (said 2027-06-13) | none | hidden by C2's date check |
| changed_city-02-after | 2 | Chicago | user_trip / destination / Chicago / trip_plan (said 2027-05-02) | none | hidden by C2's date check |
| changed_city-04-after | 2 | Boston | user / destination / Boston / trip_plan (said 2027-06-07) | none | hidden by C2's date check |
| changed_city-05-after | 2 | Cleveland | user / travel_destination / Cleveland / current_trip (said 2027-06-10) | none | hidden by C2's date check |
| changed_city-08-after | 2 | Baltimore | user / destination / Baltimore / trip (said 2027-06-25) | none | hidden by C2's date check |
| changed_city-09-after | 2 | Raleigh | user / destination / Raleigh / travel (said 2027-06-13) | none | hidden by C2's date check |

- Full archive, C2: end date on the record naming the old city: {'none': 10, 'in the text only': 3, 'date field': 3}; a shown record named the relevant city in 20 of 61 errors.
- 2,400 bytes, C2_pending_active: end date on the record naming the old city: {'none': 12}; a shown record named the relevant city in 13 of 56 errors.
- Both: end date on the record naming the old city: {'none': 22, 'in the text only': 3, 'date field': 3}; a shown record named the relevant city in 33 of 117 errors.
