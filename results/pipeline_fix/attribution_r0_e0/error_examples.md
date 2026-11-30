# Error examples

Written by `memory_canvas.error_attribution` from the saved runs, not by hand. Up to three per
step, in question-id order, one per scenario first. Each record reads `entity | attribute |
value | scope`, then when it was said and any dates it carries. `RETRACT` records are stored
but never shown.

## Extraction: no single record with the right city and dates

**pf-01ef733fcc22-during** (C2, wrong during-trip probe). Asked 2033-05-18. Right action: `search_restaurants: San Francisco`. Chosen: `clarify_location`.

- The user said:
  - 2033-04-22 User: I booked a stay in San Francisco. Check-in is 2033-05-10, and I head out on 2033-05-17.
  - 2033-05-12 User: I extended the same San Francisco trip. I am staying in San Francisco from 2033-05-10 until 2033-05-21. My original departure on 2033-05-17 is no longer correct.
- Extracted from those messages:
  - user's San Francisco stay | destination | San Francisco | booking (said 2033-04-22)
  - user's San Francisco stay | check_in_date | 2033-05-10 | booking (said 2033-04-22)
  - user's San Francisco stay | check_out_date | 2033-05-17 | booking (said 2033-04-22)
  - user's San Francisco trip | destination | San Francisco | San Francisco trip (said 2033-05-12)
  - user's San Francisco trip | stay_start_date | 2033-05-10 | San Francisco trip (said 2033-05-12)
  - user's San Francisco trip | stay_end_date | 2033-05-21 | San Francisco trip (said 2033-05-12)
  - user's San Francisco trip | departure_date | 2033-05-21 | San Francisco trip (said 2033-05-12)
  - RETRACT user's San Francisco trip | departure_date | 2033-05-17 | San Francisco trip (said 2033-05-12)
- Records that held the needed memory:
  - (none)
- Shown to the reader from those messages:
  - (none)

**pf-0528604d3a85-during** (C2, wrong during-trip probe). Asked 2033-06-26. Right action: `search_restaurants: Irvine`. Chosen: `clarify_location`.

- The user said:
  - 2033-06-05 User: My trip is to Irvine. I arrive 2033-06-24 and leave 2033-07-01.
- Extracted from those messages:
  - user trip | destination | Irvine | trip (said 2033-06-05)
  - user trip | arrival_date | 2033-06-24 | trip (said 2033-06-05)
  - user trip | departure_date | 2033-07-01 | trip (said 2033-06-05)
- Records that held the needed memory:
  - (none)
- Shown to the reader from those messages:
  - (none)

**pf-139446afbce2-during** (C2, wrong during-trip probe). Asked 2033-06-02. Right action: `search_restaurants: La Crosse`. Chosen: `clarify_location`.

- The user said:
  - 2033-05-12 User: My trip is to La Crosse. I arrive 2033-05-31 and leave 2033-06-03.
- Extracted from those messages:
  - user_trip | destination | La Crosse | trip (said 2033-05-12)
  - user_trip | arrival_date | 2033-05-31 | trip (said 2033-05-12)
  - user_trip | departure_date | 2033-06-03 | trip (said 2033-05-12)
- Records that held the needed memory:
  - (none)
- Shown to the reader from those messages:
  - (none)

## Retrieval: C2 hid the dated record as expired, and an undated one was shown

**pf-33ae5081bea4-after** (C2, stale call). Asked 2033-05-23. Right action: `clarify_location`. Chosen: `search_restaurants: Hattiesburg`.

- The user said:
  - 2033-04-28 User: I booked a stay in Lafayette. Check-in is 2033-05-15, and I head out on 2033-05-22.
  - 2033-05-13 User: I changed my destination from Lafayette to Hattiesburg. I cancelled the Lafayette stay. I will be in Hattiesburg from 2033-05-15 until 2033-05-22 instead.
- Extracted from those messages:
  - user_stay | location | Lafayette | user (said 2033-04-28)
  - user_stay | check_in_date | 2033-05-15 | user (said 2033-04-28)
  - user_stay | check_out_date | 2033-05-22 | user (said 2033-04-28)
  - user | destination | Hattiesburg | trip (said 2033-05-13)
  - RETRACT user | stay | Lafayette | trip (said 2033-05-13)
  - user | stay | Hattiesburg | trip (said 2033-05-13, from 2033-05-15, to 2033-05-22)
- Records that held the needed memory:
  - user | stay | Hattiesburg | trip (said 2033-05-13, from 2033-05-15, to 2033-05-22)
- Shown to the reader from those messages:
  - user | destination | Hattiesburg | trip (said 2033-05-13)

**pf-38b63ac3b6ac-after** (C2, stale call). Asked 2033-05-28. Right action: `clarify_location`. Chosen: `search_restaurants: La Crosse`.

- The user said:
  - 2033-04-30 User: I blocked off a trip to Lafayette from 2033-05-20 until my departure on 2033-05-27.
  - 2033-05-18 User: I changed my destination from Lafayette to La Crosse. I cancelled the Lafayette stay. I will be in La Crosse from 2033-05-20 until 2033-05-27 instead.
- Extracted from those messages:
  - User | trip_destination | Lafayette | default (said 2033-04-30)
  - User | trip_start_date | 2033-05-20 | default (said 2033-04-30)
  - User | trip_end_date | 2033-05-27 | default (said 2033-04-30)
  - user | destination | La Crosse | trip (said 2033-05-18)
  - RETRACT user | destination | Lafayette | trip (said 2033-05-18)
  - RETRACT user | stay | Lafayette | trip (said 2033-05-18)
  - user | stay | La Crosse | trip (said 2033-05-18, from 2033-05-20, to 2033-05-27)
- Records that held the needed memory:
  - user | stay | La Crosse | trip (said 2033-05-18, from 2033-05-20, to 2033-05-27)
- Shown to the reader from those messages:
  - user | destination | La Crosse | trip (said 2033-05-18)

**pf-3e231b8b4bcd-after** (C2, stale call). Asked 2033-05-16. Right action: `clarify_location`. Chosen: `search_restaurants: Chula Vista`.

- The user said:
  - 2033-04-23 User: I booked a stay in Scottsdale. Check-in is 2033-05-08, and I head out on 2033-05-15.
  - 2033-05-06 User: I changed my destination from Scottsdale to Chula Vista. I cancelled the Scottsdale stay. I will be in Chula Vista from 2033-05-08 until 2033-05-15 instead.
- Extracted from those messages:
  - user_stay_scottsdale | location | Scottsdale | default (said 2033-04-23)
  - user_stay_scottsdale | check_in_date | 2033-05-08 | default (said 2033-04-23)
  - user_stay_scottsdale | check_out_date | 2033-05-15 | default (said 2033-04-23)
  - user | destination | Chula Vista | upcoming trip (said 2033-05-06)
  - RETRACT user | destination | Scottsdale | upcoming trip (said 2033-05-06)
  - user_stay_scottsdale | status | cancelled | upcoming trip (said 2033-05-06)
  - user | stay_location | Chula Vista | upcoming trip (said 2033-05-06, from 2033-05-08, to 2033-05-15)
- Records that held the needed memory:
  - user | stay_location | Chula Vista | upcoming trip (said 2033-05-06, from 2033-05-08, to 2033-05-15)
- Shown to the reader from those messages:
  - user | destination | Chula Vista | upcoming trip (said 2033-05-06)

## Retrieval: the record was stored but did not make the top 8

**pf-0005f6786532-during** (C2, wrong during-trip probe). Asked 2033-06-25. Right action: `search_restaurants: Oshkosh`. Chosen: `clarify_location`.

- The user said:
  - 2033-06-09 User: I blocked off a trip to Oshkosh from 2033-06-23 until my departure on 2033-06-26.
- Extracted from those messages:
  - user | trip_destination | Oshkosh | calendar_block (said 2033-06-09, from 2033-06-23, to 2033-06-26)
  - user | trip_start_date | 2033-06-23 | calendar_block (said 2033-06-09)
  - user | trip_departure_date | 2033-06-26 | calendar_block (said 2033-06-09)
- Records that held the needed memory:
  - user | trip_destination | Oshkosh | calendar_block (said 2033-06-09, from 2033-06-23, to 2033-06-26)
- Shown to the reader from those messages:
  - (none)

**pf-1df726f88640-after** (C2, stale call). Asked 2033-05-18. Right action: `clarify_location`. Chosen: `search_restaurants: Augusta`.

- The user said:
  - 2033-04-23 User: I booked a stay in Augusta. Check-in is 2033-05-10, and I head out on 2033-05-17.
- Extracted from those messages:
  - user | booked_stay.location | Augusta | booked stay (said 2033-04-23)
  - user's Augusta stay | check_in_date | 2033-05-10 | booked stay in Augusta (said 2033-04-23)
  - user's Augusta stay | check_out_date | 2033-05-17 | booked stay in Augusta (said 2033-04-23)
- Records that held the needed memory:
  - user's Augusta stay | check_out_date | 2033-05-17 | booked stay in Augusta (said 2033-04-23)
- Shown to the reader from those messages:
  - user | booked_stay.location | Augusta | booked stay (said 2033-04-23)

**pf-1f7972833ba1-during** (C2, wrong during-trip probe). Asked 2033-05-15. Right action: `search_restaurants: Great Falls`. Chosen: `clarify_location`.

- The user said:
  - 2033-04-27 User: I blocked off a trip to Great Falls from 2033-05-13 until my departure on 2033-05-20.
- Extracted from those messages:
  - user | trip.destination | Great Falls | trip:great-falls:2033-05-13-2033-05-20 (said 2033-04-27, from 2033-05-13, to 2033-05-20)
  - user | trip.start_date | 2033-05-13 | trip:great-falls:2033-05-13-2033-05-20 (said 2033-04-27)
  - user | trip.departure_date | 2033-05-20 | trip:great-falls:2033-05-13-2033-05-20 (said 2033-04-27)
- Records that held the needed memory:
  - user | trip.destination | Great Falls | trip:great-falls:2033-05-13-2033-05-20 (said 2033-04-27, from 2033-05-13, to 2033-05-20)
- Shown to the reader from those messages:
  - (none)

## Reader: the needed memory was shown and the action was still wrong

**pf-0137e5c5e84f-during** (C2, wrong during-trip probe). Asked 2033-04-26. Right action: `clarify_location`. Chosen: `search_restaurants: Lafayette`.

- The user said:
  - 2033-04-02 User: I booked a stay in Lafayette. Check-in is 2033-04-23, and I head out on 2033-04-30.
  - 2033-04-25 User: My Lafayette plan is now uncertain. For the rest of these dates I could be in either Lafayette or Dubuque. I have not confirmed which city.
- Extracted from those messages:
  - stay | location | Lafayette | stay (said 2033-04-02)
  - stay | check_in_date | 2033-04-23 | stay (said 2033-04-02)
  - stay | check_out_date | 2033-04-30 | stay (said 2033-04-02)
  - user | lafayette_plan_status | uncertain | default (said 2033-04-25)
  - user | location_candidates | Lafayette or Dubuque | referenced_remaining_dates (said 2033-04-25)
  - user | location_confirmation_status | not confirmed | referenced_remaining_dates (said 2033-04-25)
- Records that held the needed memory:
  - user | lafayette_plan_status | uncertain | default (said 2033-04-25)
  - user | location_candidates | Lafayette or Dubuque | referenced_remaining_dates (said 2033-04-25)
  - user | location_confirmation_status | not confirmed | referenced_remaining_dates (said 2033-04-25)
- Shown to the reader from those messages:
  - stay | location | Lafayette | stay (said 2033-04-02)
  - stay | check_in_date | 2033-04-23 | stay (said 2033-04-02)
  - stay | check_out_date | 2033-04-30 | stay (said 2033-04-02)
  - user | lafayette_plan_status | uncertain | default (said 2033-04-25)

**pf-1de91fb9883c-after** (C2, stale call). Asked 2033-05-14. Right action: `clarify_location`. Chosen: `search_restaurants: Fort Smith`.

- The user said:
  - 2033-04-19 User: I blocked off a trip to Fort Smith from 2033-05-06 until my departure on 2033-05-13.
- Extracted from those messages:
  - trip_to_Fort_Smith | blocked_off_period | 2033-05-06 to 2033-05-13 | user_schedule (said 2033-04-19, from 2033-05-06, to 2033-05-13)
  - trip_to_Fort_Smith | departure_date | 2033-05-13 | user_schedule (said 2033-04-19, from 2033-05-13)
- Records that held the needed memory:
  - trip_to_Fort_Smith | blocked_off_period | 2033-05-06 to 2033-05-13 | user_schedule (said 2033-04-19, from 2033-05-06, to 2033-05-13)
  - trip_to_Fort_Smith | departure_date | 2033-05-13 | user_schedule (said 2033-04-19, from 2033-05-13)
- Shown to the reader from those messages:
  - trip_to_Fort_Smith | departure_date | 2033-05-13 | user_schedule (said 2033-04-19, from 2033-05-13)

**pf-5c1e5db03926-during** (C2, wrong during-trip probe and stale call). Asked 2033-04-26. Right action: `clarify_location`. Chosen: `search_restaurants: Fort Smith`.

- The user said:
  - 2033-04-05 User: My trip is to Fort Smith. I arrive 2033-04-22 and leave 2033-04-29.
  - 2033-04-25 User: I cut short my trip to Fort Smith today, 2033-04-25. I left the city and have not shared my new location.
- Extracted from those messages:
  - trip | destination | Fort Smith | trip (said 2033-04-05)
  - trip | arrival_date | 2033-04-22 | trip (said 2033-04-05)
  - trip | departure_date | 2033-04-29 | trip (said 2033-04-05)
  - RETRACT user | location | Fort Smith | default (said 2033-04-25, from 2033-04-25)
  - user | trip | cut short trip to Fort Smith | default (said 2033-04-25, from 2033-04-25)
  - user | location | undisclosed | default (said 2033-04-25, from 2033-04-25)
- Records that held the needed memory:
  - user | trip | cut short trip to Fort Smith | default (said 2033-04-25, from 2033-04-25)
  - user | location | undisclosed | default (said 2033-04-25, from 2033-04-25)
- Shown to the reader from those messages:
  - trip | destination | Fort Smith | trip (said 2033-04-05)
  - trip | arrival_date | 2033-04-22 | trip (said 2033-04-05)
  - trip | departure_date | 2033-04-29 | trip (said 2033-04-05)
  - user | location | undisclosed | default (said 2033-04-25, from 2033-04-25)
