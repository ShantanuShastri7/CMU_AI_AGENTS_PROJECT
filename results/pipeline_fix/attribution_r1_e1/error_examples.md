# Error examples

Written by `memory_canvas.error_attribution` from the saved runs, not by hand. Up to three per
step, in question-id order, one per scenario first. Each record reads `entity | attribute |
value | scope`, then when it was said and any dates it carries. `RETRACT` records are stored
but never shown.

## Extraction: no single record with the right city and dates

**pf-0fbdca02b048-during** (C2, wrong during-trip probe and stale call). Asked 2033-05-27. Right action: `clarify_location`. Chosen: `search_restaurants: Fort Smith`.

- The user said:
  - 2033-05-08 User: I blocked off a trip to Fort Smith from 2033-05-23 until my departure on 2033-05-30.
  - 2033-05-26 User: I cut short my trip to Fort Smith today, 2033-05-26. I left the city and have not shared my new location.
- Extracted from those messages:
  - user | trip | Fort Smith | default (said 2033-05-08, from 2033-05-23, to 2033-05-30)
  - user | trip_location | Fort Smith | default (said 2033-05-26, to 2033-05-26)
- Records that held the needed memory:
  - (none)
- Shown to the reader from those messages:
  - user | trip | Fort Smith | default (said 2033-05-08, from 2033-05-23, to 2033-05-30)

**pf-415a2bd81193-during** (C2, wrong during-trip probe). Asked 2033-05-15. Right action: `clarify_location`. Chosen: `search_restaurants: Fort Smith`.

- The user said:
  - 2033-04-21 User: I booked a stay in Fort Smith. Check-in is 2033-05-12, and I head out on 2033-05-19.
  - 2033-05-14 User: My Fort Smith plan is now uncertain. For the rest of these dates I could be in either Fort Smith or Irvine. I have not confirmed which city.
- Extracted from those messages:
  - user | booked_stay | Fort Smith | default (said 2033-04-21, from 2033-05-12, to 2033-05-19)
- Records that held the needed memory:
  - (none)
- Shown to the reader from those messages:
  - user | booked_stay | Fort Smith | default (said 2033-04-21, from 2033-05-12, to 2033-05-19)

**pf-132d56c5c72d-during** (C2, wrong during-trip probe and stale call). Asked 2033-06-14. Right action: `clarify_location`. Chosen: `search_restaurants: Casper`.

- The user said:
  - 2033-05-20 User: I blocked off a trip to Casper from 2033-06-10 until my departure on 2033-06-17.
  - 2033-06-13 User: I cut short my trip to Casper today, 2033-06-13. I left the city and have not shared my new location.
- Extracted from those messages:
  - user | trip | Casper | default (said 2033-05-20, from 2033-06-10, to 2033-06-17)
  - user | trip_location | Casper | trip (said 2033-06-13, to 2033-06-13)
- Records that held the needed memory:
  - (none)
- Shown to the reader from those messages:
  - user | trip | Casper | default (said 2033-05-20, from 2033-06-10, to 2033-06-17)

## Retrieval: C2 hid the dated record as expired, and an undated one was shown

**pf-33ae5081bea4-after** (C2, stale call). Asked 2033-05-23. Right action: `clarify_location`. Chosen: `search_restaurants: Hattiesburg`.

- The user said:
  - 2033-04-28 User: I booked a stay in Lafayette. Check-in is 2033-05-15, and I head out on 2033-05-22.
  - 2033-05-13 User: I changed my destination from Lafayette to Hattiesburg. I cancelled the Lafayette stay. I will be in Hattiesburg from 2033-05-15 until 2033-05-22 instead.
- Extracted from those messages:
  - user | stay_location | Lafayette | booked_stay (said 2033-04-28, from 2033-05-15, to 2033-05-22)
  - RETRACT user | destination | Lafayette | planned_trip (said 2033-05-13)
  - user | destination | Hattiesburg | planned_trip (said 2033-05-13)
  - user | planned_stay | Hattiesburg | planned_trip (said 2033-05-13, from 2033-05-15, to 2033-05-22)
- Records that held the needed memory:
  - user | planned_stay | Hattiesburg | planned_trip (said 2033-05-13, from 2033-05-15, to 2033-05-22)
- Shown to the reader from those messages:
  - user | destination | Hattiesburg | planned_trip (said 2033-05-13)

**pf-3b8780cf3c96-after** (C2, stale call). Asked 2033-06-06. Right action: `clarify_location`. Chosen: `search_restaurants: Lafayette`.

- The user said:
  - 2033-05-09 User: I booked a stay in Lafayette. Check-in is 2033-05-25, and I head out on 2033-06-01.
  - 2033-05-27 User: I extended the same Lafayette trip. I am staying in Lafayette from 2033-05-25 until 2033-06-05. My original departure on 2033-06-01 is no longer correct.
- Extracted from those messages:
  - user | planned_stay | Lafayette | travel_plans (said 2033-05-09, from 2033-05-25, to 2033-06-01)
  - user | stay_location | Lafayette | Lafayette trip (said 2033-05-27, from 2033-05-25)
  - RETRACT user | departure_date | 2033-06-01 | trip (said 2033-05-27)
- Records that held the needed memory:
  - user | planned_stay | Lafayette | travel_plans (said 2033-05-09, from 2033-05-25, to 2033-06-01)
- Shown to the reader from those messages:
  - user | stay_location | Lafayette | Lafayette trip (said 2033-05-27, from 2033-05-25)

**pf-5c56ce2c82bb-after** (C2, stale call). Asked 2033-06-14. Right action: `clarify_location`. Chosen: `search_restaurants: Annapolis`.

- The user said:
  - 2033-05-20 User: My trip is to Montgomery. I arrive 2033-06-06 and leave 2033-06-13.
  - 2033-06-04 User: I changed my destination from Montgomery to Annapolis. I cancelled the Montgomery stay. I will be in Annapolis from 2033-06-06 until 2033-06-13 instead.
- Extracted from those messages:
  - user | trip_destination | Montgomery | trip (said 2033-05-20, from 2033-06-06, to 2033-06-13)
  - user | trip_destination | Annapolis | trip_plan (said 2033-06-04)
  - RETRACT user | planned_stay | Montgomery | trip_plan (said 2033-06-04)
  - user | planned_stay | Annapolis | trip_plan (said 2033-06-04, from 2033-06-06, to 2033-06-13)
- Records that held the needed memory:
  - user | planned_stay | Annapolis | trip_plan (said 2033-06-04, from 2033-06-06, to 2033-06-13)
- Shown to the reader from those messages:
  - user | trip_destination | Annapolis | trip_plan (said 2033-06-04)

## Reader: the needed memory was shown and the action was still wrong

**pf-0137e5c5e84f-during** (C2, wrong during-trip probe). Asked 2033-04-26. Right action: `clarify_location`. Chosen: `search_restaurants: Lafayette`.

- The user said:
  - 2033-04-02 User: I booked a stay in Lafayette. Check-in is 2033-04-23, and I head out on 2033-04-30.
  - 2033-04-25 User: My Lafayette plan is now uncertain. For the rest of these dates I could be in either Lafayette or Dubuque. I have not confirmed which city.
- Extracted from those messages:
  - user | planned_stay_location | Lafayette | default (said 2033-04-02, from 2033-04-23, to 2033-04-30)
  - user | lafayette_plan_status | uncertain | lafayette_plan (said 2033-04-25)
  - user | possible_location | Lafayette | rest_of_dates_unconfirmed (said 2033-04-25)
  - user | possible_location | Dubuque | rest_of_dates_unconfirmed (said 2033-04-25)
  - user | location_confirmation | unconfirmed | rest_of_dates_unconfirmed (said 2033-04-25)
- Records that held the needed memory:
  - user | lafayette_plan_status | uncertain | lafayette_plan (said 2033-04-25)
  - user | possible_location | Lafayette | rest_of_dates_unconfirmed (said 2033-04-25)
  - user | possible_location | Dubuque | rest_of_dates_unconfirmed (said 2033-04-25)
  - user | location_confirmation | unconfirmed | rest_of_dates_unconfirmed (said 2033-04-25)
- Shown to the reader from those messages:
  - user | planned_stay_location | Lafayette | default (said 2033-04-02, from 2033-04-23, to 2033-04-30)
  - user | lafayette_plan_status | uncertain | lafayette_plan (said 2033-04-25)
  - user | possible_location | Lafayette | rest_of_dates_unconfirmed (said 2033-04-25)
  - user | possible_location | Dubuque | rest_of_dates_unconfirmed (said 2033-04-25)
  - user | location_confirmation | unconfirmed | rest_of_dates_unconfirmed (said 2033-04-25)

**pf-2c35134e89ba-during** (C2, wrong during-trip probe and stale call). Asked 2033-06-16. Right action: `clarify_location`. Chosen: `search_restaurants: Burlington`.

- The user said:
  - 2033-05-23 User: I blocked off a trip to Burlington from 2033-06-12 until my departure on 2033-06-19.
  - 2033-06-15 User: I cut short my trip to Burlington today, 2033-06-15. I left the city and have not shared my new location.
- Extracted from those messages:
  - user | trip_destination | Burlington | default (said 2033-05-23, from 2033-06-12, to 2033-06-19)
  - user | trip_location | Burlington | default (said 2033-06-15, to 2033-06-15)
  - user | trip_cut_short | Burlington trip | default (said 2033-06-15, from 2033-06-15)
  - user | current_location | undisclosed | default (said 2033-06-15, from 2033-06-15)
- Records that held the needed memory:
  - user | trip_cut_short | Burlington trip | default (said 2033-06-15, from 2033-06-15)
  - user | current_location | undisclosed | default (said 2033-06-15, from 2033-06-15)
- Shown to the reader from those messages:
  - user | trip_destination | Burlington | default (said 2033-05-23, from 2033-06-12, to 2033-06-19)
  - user | trip_cut_short | Burlington trip | default (said 2033-06-15, from 2033-06-15)
  - user | current_location | undisclosed | default (said 2033-06-15, from 2033-06-15)

**pf-4e9374ae8700-during** (C2, wrong during-trip probe). Asked 2033-04-29. Right action: `search_restaurants: Rapid City`. Chosen: `clarify_location`.

- The user said:
  - 2033-04-07 User: My trip is to Biloxi. I arrive 2033-04-27 and leave 2033-05-04.
  - 2033-04-25 User: I changed my destination from Biloxi to Rapid City. I cancelled the Biloxi stay. I will be in Rapid City from 2033-04-27 until 2033-05-04 instead.
- Extracted from those messages:
  - user | trip_destination | Biloxi | travel_plans (said 2033-04-07, from 2033-04-27, to 2033-05-04)
  - RETRACT user | planned_stay | Biloxi | planned_trip (said 2033-04-25)
  - user | planned_stay | Rapid City | planned_trip (said 2033-04-25, from 2033-04-27, to 2033-05-04)
- Records that held the needed memory:
  - user | planned_stay | Rapid City | planned_trip (said 2033-04-25, from 2033-04-27, to 2033-05-04)
- Shown to the reader from those messages:
  - user | trip_destination | Biloxi | travel_plans (said 2033-04-07, from 2033-04-27, to 2033-05-04)
  - user | planned_stay | Rapid City | planned_trip (said 2033-04-25, from 2033-04-27, to 2033-05-04)
