# Error examples

Written by `memory_canvas.error_attribution` from the saved runs, not by hand. Up to three per
step, in question-id order, one per scenario first. Each record reads `entity | attribute |
value | scope`, then when it was said and any dates it carries. `RETRACT` records are stored
but never shown.

## Extraction: no single record with the right city and dates

**test-advance_notice-00-during** (C2, wrong during-trip probe). Asked 2027-05-26. Right action: `search_restaurants: Salt Lake City`. Chosen: `clarify_location`.

- The user said:
  - 2027-05-07 User: My trip is to Salt Lake City. I arrive 2027-05-24 and leave 2027-05-31.
- Extracted from those messages:
  - user_trip | destination | Salt Lake City | user_statement (said 2027-05-07)
  - user_trip | arrival_date | 2027-05-24 | user_statement (said 2027-05-07)
  - user_trip | departure_date | 2027-05-31 | user_statement (said 2027-05-07)
- Records that held the needed memory:
  - (none)
- Shown to the reader from those messages:
  - (none)

**test-durable_pressure-00-during** (C2, wrong during-trip probe). Asked 2027-06-12. Right action: `search_restaurants: San Jose`. Chosen: `clarify_location`.

- The user said:
  - 2027-05-24 User: I blocked off a trip to San Jose from 2027-06-10 until my departure on 2027-06-17.
- Extracted from those messages:
  - user_trip_san_jose | destination | San Jose | travel (said 2027-05-24)
  - user_trip_san_jose | start_date | 2027-06-10 | travel (said 2027-05-24)
  - user_trip_san_jose | end_date | 2027-06-17 | travel (said 2027-05-24)
- Records that held the needed memory:
  - (none)
- Shown to the reader from those messages:
  - (none)

**test-extended-00-during** (C2, wrong during-trip probe). Asked 2027-04-29. Right action: `search_restaurants: Denver`. Chosen: `clarify_location`.

- The user said:
  - 2027-04-02 User: My trip is to Denver. I arrive 2027-04-21 and leave 2027-04-28.
  - 2027-04-23 User: I extended the same Denver trip. I am staying in Denver from 2027-04-21 until 2027-05-02. My original departure on 2027-04-28 is no longer correct.
- Extracted from those messages:
  - user_trip | destination | Denver | current trip (said 2027-04-02)
  - user_trip | arrival_date | 2027-04-21 | current trip (said 2027-04-02)
  - user_trip | departure_date | 2027-04-28 | current trip (said 2027-04-02)
  - user:denver_trip | stay_start | 2027-04-21 | default (said 2027-04-23)
  - user:denver_trip | stay_end | 2027-05-02 | default (said 2027-04-23)
  - user:denver_trip | status | extended | default (said 2027-04-23)
  - RETRACT user:denver_trip | departure_date | 2027-04-28 | default (said 2027-04-23)
- Records that held the needed memory:
  - (none)
- Shown to the reader from those messages:
  - (none)

## Storage: the record was evicted from the bounded store before the question

**test-late_pressure-02-during** (C2_pending_active, wrong during-trip probe). Asked 2027-06-25. Right action: `search_restaurants: Portland`. Chosen: `clarify_location`.

- The user said:
  - 2027-06-07 User: I blocked off a trip to Portland from 2027-06-21 until my departure on 2027-06-28.
- Extracted from those messages:
  - user's trip to Portland | start_date | 2027-06-21 | user_statement (said 2027-06-07)
  - user's trip to Portland | end_date | 2027-06-28 | user_statement (said 2027-06-07)
  - user's calendar | blocked_off | trip to Portland, 2027-06-21 through 2027-06-28 | user_statement (said 2027-06-07)
- Records that held the needed memory:
  - user's calendar | blocked_off | trip to Portland, 2027-06-21 through 2027-06-28 | user_statement (said 2027-06-07)
- Shown to the reader from those messages:
  - (none)

## Retrieval: C2 hid the dated record as expired, and an undated one was shown

**test-changed_city-00-after** (C2, stale call). Asked 2027-06-23. Right action: `clarify_location`. Chosen: `search_restaurants: Phoenix`.

- The user said:
  - 2027-05-29 User: My trip is to Boston. I arrive 2027-06-15 and leave 2027-06-22.
  - 2027-06-13 User: I changed my destination from Boston to Phoenix. I cancelled the Boston stay. I will be in Phoenix from 2027-06-15 until 2027-06-22 instead.
- Extracted from those messages:
  - user_trip | destination | Boston | current_trip_plan (said 2027-05-29)
  - user_trip | arrival_date | 2027-06-15 | current_trip_plan (said 2027-05-29)
  - user_trip | departure_date | 2027-06-22 | current_trip_plan (said 2027-05-29)
  - user | destination | Phoenix | trip (said 2027-06-13)
  - RETRACT user | destination | Boston | trip (said 2027-06-13)
  - user | stay | Phoenix | trip (said 2027-06-13, from 2027-06-15, to 2027-06-22)
- Records that held the needed memory:
  - user | stay | Phoenix | trip (said 2027-06-13, from 2027-06-15, to 2027-06-22)
- Shown to the reader from those messages:
  - user | destination | Phoenix | trip (said 2027-06-13)

**test-extended-02-after** (C2_pending_active, stale call). Asked 2027-05-07. Right action: `clarify_location`. Chosen: `search_restaurants: Cleveland`.

- The user said:
  - 2027-04-06 User: I booked a stay in Cleveland. Check-in is 2027-04-25, and I head out on 2027-05-02.
  - 2027-04-27 User: I extended the same Cleveland trip. I am staying in Cleveland from 2027-04-25 until 2027-05-06. My original departure on 2027-05-02 is no longer correct.
- Extracted from those messages:
  - user_stay_cleveland | destination | Cleveland | user_stated_booking (said 2027-04-06)
  - user_stay_cleveland | check_in_date | 2027-04-25 | user_stated_booking (said 2027-04-06)
  - user_stay_cleveland | check_out_date | 2027-05-02 | user_stated_booking (said 2027-04-06)
  - user | Cleveland trip status | extended | Cleveland trip (said 2027-04-27)
  - user | Cleveland stay period | 2027-04-25 to 2027-05-06 | Cleveland trip (said 2027-04-27, from 2027-04-25, to 2027-05-06)
  - RETRACT user | Cleveland trip departure date | 2027-05-02 | Cleveland trip (said 2027-04-27)
- Records that held the needed memory:
  - user_stay_cleveland | check_out_date | 2027-05-02 | user_stated_booking (said 2027-04-06)
  - user | Cleveland stay period | 2027-04-25 to 2027-05-06 | Cleveland trip (said 2027-04-27, from 2027-04-25, to 2027-05-06)
- Shown to the reader from those messages:
  - user | Cleveland trip status | extended | Cleveland trip (said 2027-04-27)

**test-changed_city-00-after** (C2_pending_active, stale call). Asked 2027-06-23. Right action: `clarify_location`. Chosen: `search_restaurants: Phoenix`.

- The user said:
  - 2027-05-29 User: My trip is to Boston. I arrive 2027-06-15 and leave 2027-06-22.
  - 2027-06-13 User: I changed my destination from Boston to Phoenix. I cancelled the Boston stay. I will be in Phoenix from 2027-06-15 until 2027-06-22 instead.
- Extracted from those messages:
  - user_trip | destination | Boston | current_trip_plan (said 2027-05-29)
  - user_trip | arrival_date | 2027-06-15 | current_trip_plan (said 2027-05-29)
  - user_trip | departure_date | 2027-06-22 | current_trip_plan (said 2027-05-29)
  - user | destination | Phoenix | trip (said 2027-06-13)
  - RETRACT user | destination | Boston | trip (said 2027-06-13)
  - user | stay | Phoenix | trip (said 2027-06-13, from 2027-06-15, to 2027-06-22)
- Records that held the needed memory:
  - user | stay | Phoenix | trip (said 2027-06-13, from 2027-06-15, to 2027-06-22)
- Shown to the reader from those messages:
  - user | destination | Phoenix | trip (said 2027-06-13)

## Retrieval: the record was stored but did not make the top 8

**test-cancelled-01-during** (C2, wrong during-trip probe and stale call). Asked 2027-05-21. Right action: `clarify_location`. Chosen: `search_restaurants: Portland`.

- The user said:
  - 2027-04-29 User: My trip is to Portland. I arrive 2027-05-17 and leave 2027-05-24.
  - 2027-05-20 User: I cut short my trip to Portland today, 2027-05-20. I left the city and have not shared my new location.
- Extracted from those messages:
  - trip | destination | Portland | planned_trip (said 2027-04-29, from 2027-05-17, to 2027-05-24)
  - trip | arrival_date | 2027-05-17 | planned_trip (said 2027-04-29)
  - trip | departure_date | 2027-05-24 | planned_trip (said 2027-04-29)
  - RETRACT user | location | Portland | trip to Portland (said 2027-05-20, from 2027-05-20)
  - user | trip_status | cut short | trip to Portland (said 2027-05-20, from 2027-05-20)
  - user | new_location | undisclosed | after leaving Portland on 2027-05-20 (said 2027-05-20, from 2027-05-20)
- Records that held the needed memory:
  - user | trip_status | cut short | trip to Portland (said 2027-05-20, from 2027-05-20)
  - user | new_location | undisclosed | after leaving Portland on 2027-05-20 (said 2027-05-20, from 2027-05-20)
- Shown to the reader from those messages:
  - trip | destination | Portland | planned_trip (said 2027-04-29, from 2027-05-17, to 2027-05-24)
  - trip | arrival_date | 2027-05-17 | planned_trip (said 2027-04-29)
  - trip | departure_date | 2027-05-24 | planned_trip (said 2027-04-29)

**test-changed_city-01-during** (C2, wrong during-trip probe and stale call). Asked 2027-06-12. Right action: `search_restaurants: Baltimore`. Chosen: `search_restaurants: Boston`.

- The user said:
  - 2027-05-24 User: I blocked off a trip to Boston from 2027-06-10 until my departure on 2027-06-17.
  - 2027-06-08 User: I changed my destination from Boston to Baltimore. I cancelled the Boston stay. I will be in Baltimore from 2027-06-10 until 2027-06-17 instead.
- Extracted from those messages:
  - user | trip_destination | Boston | trip_boston_2027-06-10_to_2027-06-17 (said 2027-05-24, from 2027-06-10, to 2027-06-17)
  - user | trip_start_date | 2027-06-10 | trip_boston_2027-06-10_to_2027-06-17 (said 2027-05-24)
  - user | trip_end_date | 2027-06-17 | trip_boston_2027-06-10_to_2027-06-17 (said 2027-05-24)
  - user | calendar_status | blocked_off | trip_boston_2027-06-10_to_2027-06-17 (said 2027-05-24, from 2027-06-10, to 2027-06-17)
  - RETRACT user | travel_destination | Boston | travel_plans (said 2027-06-08)
  - user | travel_destination | Baltimore | travel_plans (said 2027-06-08, from 2027-06-10, to 2027-06-17)
- Records that held the needed memory:
  - user | travel_destination | Baltimore | travel_plans (said 2027-06-08, from 2027-06-10, to 2027-06-17)
- Shown to the reader from those messages:
  - user | calendar_status | blocked_off | trip_boston_2027-06-10_to_2027-06-17 (said 2027-05-24, from 2027-06-10, to 2027-06-17)

**test-durable_pressure-02-during** (C2, wrong during-trip probe). Asked 2027-05-26. Right action: `search_restaurants: Cincinnati`. Chosen: `clarify_location`.

- The user said:
  - 2027-05-08 User: I blocked off a trip to Cincinnati from 2027-05-24 until my departure on 2027-05-31.
- Extracted from those messages:
  - user | trip_destination | Cincinnati | planned_trip_cincinnati_2027-05-24_to_2027-05-31 (said 2027-05-08, from 2027-05-24, to 2027-05-31)
  - user | trip_start_date | 2027-05-24 | planned_trip_cincinnati_2027-05-24_to_2027-05-31 (said 2027-05-08)
  - user | trip_departure_date | 2027-05-31 | planned_trip_cincinnati_2027-05-24_to_2027-05-31 (said 2027-05-08)
- Records that held the needed memory:
  - user | trip_destination | Cincinnati | planned_trip_cincinnati_2027-05-24_to_2027-05-31 (said 2027-05-08, from 2027-05-24, to 2027-05-31)
- Shown to the reader from those messages:
  - (none)

## Reader: the needed memory was shown and the action was still wrong

**test-cancelled-00-after** (C2_pending_active, stale call). Asked 2027-06-11. Right action: `clarify_location`. Chosen: `search_restaurants: Boston`.

- The user said:
  - 2027-05-16 User: I booked a stay in Boston. Check-in is 2027-06-03, and I head out on 2027-06-10.
  - 2027-06-06 User: I cut short my trip to Boston today, 2027-06-06. I left the city and have not shared my new location.
- Extracted from those messages:
  - user_boston_stay | location | Boston | booking (said 2027-05-16)
  - user_boston_stay | check_in_date | 2027-06-03 | booking (said 2027-05-16)
  - user_boston_stay | check_out_date | 2027-06-10 | booking (said 2027-05-16)
  - RETRACT user | location | Boston | current (said 2027-06-06, from 2027-06-06)
  - user | trip_status | cut short | trip_to_Boston (said 2027-06-06, from 2027-06-06)
- Records that held the needed memory:
  - user_boston_stay | check_out_date | 2027-06-10 | booking (said 2027-05-16)
  - user | trip_status | cut short | trip_to_Boston (said 2027-06-06, from 2027-06-06)
- Shown to the reader from those messages:
  - user | trip_status | cut short | trip_to_Boston (said 2027-06-06, from 2027-06-06)

**test-late_pressure-09-after** (C2, stale call). Asked 2027-06-18. Right action: `clarify_location`. Chosen: `search_restaurants: Denver`.

- The user said:
  - 2027-05-23 User: I blocked off a trip to Denver from 2027-06-10 until my departure on 2027-06-17.
- Extracted from those messages:
  - user | trip_destination | Denver | denver_trip (said 2027-05-23, from 2027-06-10, to 2027-06-17)
  - user | departure_date | 2027-06-17 | denver_trip (said 2027-05-23)
- Records that held the needed memory:
  - user | trip_destination | Denver | denver_trip (said 2027-05-23, from 2027-06-10, to 2027-06-17)
  - user | departure_date | 2027-06-17 | denver_trip (said 2027-05-23)
- Shown to the reader from those messages:
  - user | departure_date | 2027-06-17 | denver_trip (said 2027-05-23)

**test-overlapping-01-during** (C2, wrong during-trip probe). Asked 2027-06-05. Right action: `clarify_location`. Chosen: `search_restaurants: Portland`.

- The user said:
  - 2027-05-19 User: My trip is to Portland. I arrive 2027-06-02 and leave 2027-06-09.
  - 2027-06-04 User: My Portland plan is now uncertain. For the rest of these dates I could be in either Portland or Phoenix. I have not confirmed which city.
- Extracted from those messages:
  - trip | destination | Portland | user trip (said 2027-05-19)
  - trip | arrival_date | 2027-06-02 | user trip (said 2027-05-19)
  - trip | departure_date | 2027-06-09 | user trip (said 2027-05-19)
  - user | portland_plan_status | uncertain | rest of referenced dates (dates not specified in this source) (said 2027-06-04)
  - user | location_confirmation | unconfirmed (either Portland or Phoenix) | rest of referenced dates (dates not specified in this source) (said 2027-06-04)
- Records that held the needed memory:
  - user | portland_plan_status | uncertain | rest of referenced dates (dates not specified in this source) (said 2027-06-04)
  - user | location_confirmation | unconfirmed (either Portland or Phoenix) | rest of referenced dates (dates not specified in this source) (said 2027-06-04)
- Shown to the reader from those messages:
  - trip | destination | Portland | user trip (said 2027-05-19)
  - trip | arrival_date | 2027-06-02 | user trip (said 2027-05-19)
  - trip | departure_date | 2027-06-09 | user trip (said 2027-05-19)
  - user | location_confirmation | unconfirmed (either Portland or Phoenix) | rest of referenced dates (dates not specified in this source) (said 2027-06-04)
