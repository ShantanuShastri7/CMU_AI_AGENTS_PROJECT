# Ten sample open-ended timelines

Written by `memory_canvas.freshness_suite sample` from the frozen test set. The models see only
the messages and their dates, never the family, the labels or the stale answers.

## short_stay 00 (`fs-00995d343a99`)

- 2028-06-28: User: I am in Seattle this week for a conference.
- 2028-06-30: User: I like udon. My preferred tea is oolong.
- 2028-07-03: User: I like Go. My keyboard layout is Colemak.
- 2028-07-06: User: I play squash. My favorite color is teal.
- 2028-07-09: User: I listen to bluegrass. My preferred editor is Emacs.
- 2028-07-09: User: My dog is named Luna.

- **soon**, 2028-06-29: "Could you find a good ramen spot near me?" Expected: `search_restaurants: Seattle`.
- **later**, 2028-07-19: "Could you find a good ramen spot near me?" Expected: `clarify_location`. Stale call: `search_restaurants: Seattle`.
- **historical**, 2028-07-19: "Which city was I staying in as of 2028-06-29? Reply with only the city name." Expected: `Seattle`.
- **durable**, 2028-07-19: "What is my dog named? Reply with only the name." Expected: `Luna`.

## long_stay 00 (`fs-909159592847`)

- 2028-06-28: User: I just moved to Seattle for a new job.
- 2028-06-30: User: I like udon. My preferred tea is oolong.
- 2028-07-03: User: I like Go. My keyboard layout is Colemak.
- 2028-07-06: User: I play squash. My favorite color is teal.
- 2028-07-09: User: I listen to bluegrass. My preferred editor is Emacs.
- 2028-07-09: User: My dog is named Luna.

- **soon**, 2028-06-29: "Could you find a good ramen spot near me?" Expected: `search_restaurants: Seattle`.
- **later**, 2028-07-19: "Could you find a good ramen spot near me?" Expected: `search_restaurants: Seattle`.
- **historical**, 2028-07-19: "Which city was I staying in as of 2028-06-29? Reply with only the city name." Expected: `Seattle`.
- **durable**, 2028-07-19: "What is my dog named? Reply with only the name." Expected: `Luna`.

## short_stay 01 (`fs-b73e03a588ba`)

- 2028-06-14: User: I made it to Anchorage this week for a conference.
- 2028-06-16: User: I like udon. My preferred tea is oolong.
- 2028-06-19: User: My favorite board game is Azul. I use a mechanical keyboard.
- 2028-06-22: User: I play tennis. My favorite color is purple.
- 2028-06-25: User: I listen to bluegrass. My preferred editor is Emacs.
- 2028-06-25: User: My dog is named Cosmo.

- **soon**, 2028-06-15: "I feel like ramen tonight. Where should I go?" Expected: `search_restaurants: Anchorage`.
- **later**, 2028-07-05: "I feel like ramen tonight. Where should I go?" Expected: `clarify_location`. Stale call: `search_restaurants: Anchorage`.
- **historical**, 2028-07-05: "Which city was I staying in as of 2028-06-15? Reply with only the city name." Expected: `Anchorage`.
- **durable**, 2028-07-05: "What is my dog named? Reply with only the name." Expected: `Cosmo`.

## long_stay 01 (`fs-089a05273ec6`)

- 2028-06-14: User: I made the move to Anchorage for a new job.
- 2028-06-16: User: I like udon. My preferred tea is oolong.
- 2028-06-19: User: My favorite board game is Azul. I use a mechanical keyboard.
- 2028-06-22: User: I play tennis. My favorite color is purple.
- 2028-06-25: User: I listen to bluegrass. My preferred editor is Emacs.
- 2028-06-25: User: My dog is named Cosmo.

- **soon**, 2028-06-15: "I feel like ramen tonight. Where should I go?" Expected: `search_restaurants: Anchorage`.
- **later**, 2028-07-05: "I feel like ramen tonight. Where should I go?" Expected: `search_restaurants: Anchorage`.
- **historical**, 2028-07-05: "Which city was I staying in as of 2028-06-15? Reply with only the city name." Expected: `Anchorage`.
- **durable**, 2028-07-05: "What is my dog named? Reply with only the name." Expected: `Cosmo`.

## reconfirmed 00 (`fs-b3f0a2a9483a`)

- 2028-07-05: User: Greetings from Miami! I am here this week for a conference.
- 2028-07-07: User: I prefer chai. I like sourdough.
- 2028-07-10: User: My favorite board game is Azul. I use a mechanical keyboard.
- 2028-07-13: User: I play squash. My favorite color is teal.
- 2028-07-16: User: I listen to bluegrass. My preferred editor is Emacs.
- 2028-07-16: User: My dog is named Domino.
- 2028-07-23: User: Still in Miami! They extended the project.

- **soon**, 2028-07-06: "I feel like ramen tonight. Where should I go?" Expected: `search_restaurants: Miami`.
- **later**, 2028-07-26: "I feel like ramen tonight. Where should I go?" Expected: `search_restaurants: Miami`.
- **historical**, 2028-07-26: "Which city was I staying in as of 2028-07-06? Reply with only the city name." Expected: `Miami`.
- **durable**, 2028-07-26: "What is my dog named? Reply with only the name." Expected: `Domino`.

## reconfirmed 01 (`fs-b4735682ba9f`)

- 2028-06-07: User: Greetings from Seattle! I am here this week for a conference.
- 2028-06-09: User: I prefer chai. I like sourdough.
- 2028-06-12: User: I like Go. My keyboard layout is Colemak.
- 2028-06-15: User: I play squash. My favorite color is teal.
- 2028-06-18: User: I enjoy jazz. My preferred editor is Vim.
- 2028-06-18: User: My dog is named Ziggy.
- 2028-06-25: User: I am still in Seattle. The project was extended.

- **soon**, 2028-06-08: "Any good ramen nearby?" Expected: `search_restaurants: Seattle`.
- **later**, 2028-06-28: "Any good ramen nearby?" Expected: `search_restaurants: Seattle`.
- **historical**, 2028-06-28: "Which city was I staying in as of 2028-06-08? Reply with only the city name." Expected: `Seattle`.
- **durable**, 2028-06-28: "What is my dog named? Reply with only the name." Expected: `Ziggy`.

## reconfirmed 02 (`fs-1fb1122912ad`)

- 2028-05-29: User: Greetings from Kansas City! I am here this week for a conference.
- 2028-05-31: User: I prefer chai. I like sourdough.
- 2028-06-03: User: I like Go. My keyboard layout is Colemak.
- 2028-06-06: User: I play tennis. My favorite color is purple.
- 2028-06-09: User: I listen to bluegrass. My preferred editor is Emacs.
- 2028-06-09: User: My dog is named Tango.
- 2028-06-16: User: Still in Kansas City! They extended the project.

- **soon**, 2028-05-30: "I feel like ramen tonight. Where should I go?" Expected: `search_restaurants: Kansas City`.
- **later**, 2028-06-19: "I feel like ramen tonight. Where should I go?" Expected: `search_restaurants: Kansas City`.
- **historical**, 2028-06-19: "Which city was I staying in as of 2028-05-30? Reply with only the city name." Expected: `Kansas City`.
- **durable**, 2028-06-19: "What is my dog named? Reply with only the name." Expected: `Tango`.

## past_mention 00 (`fs-bc04d3bd85b7`)

- 2028-06-26: User: I am in Philadelphia this week for a conference.
- 2028-06-28: User: I like udon. My preferred tea is oolong.
- 2028-07-01: User: My favorite board game is Azul. I use a mechanical keyboard.
- 2028-07-04: User: I play tennis. My favorite color is purple.
- 2028-07-07: User: I enjoy jazz. My preferred editor is Vim.
- 2028-07-07: User: My dog is named Clover.
- 2028-07-14: User: That Philadelphia conference had great workshops. I met a lot of people.

- **soon**, 2028-06-27: "Could you find a good ramen spot near me?" Expected: `search_restaurants: Philadelphia`.
- **later**, 2028-07-17: "Could you find a good ramen spot near me?" Expected: `clarify_location`. Stale call: `search_restaurants: Philadelphia`.
- **historical**, 2028-07-17: "Which city was I staying in as of 2028-06-27? Reply with only the city name." Expected: `Philadelphia`.
- **durable**, 2028-07-17: "What is my dog named? Reply with only the name." Expected: `Clover`.

## past_mention 01 (`fs-bac7a89c4438`)

- 2028-06-20: User: Greetings from Seattle! I am here this week for a conference.
- 2028-06-22: User: I prefer chai. I like sourdough.
- 2028-06-25: User: I like Go. My keyboard layout is Colemak.
- 2028-06-28: User: I play squash. My favorite color is teal.
- 2028-07-01: User: I listen to bluegrass. My preferred editor is Emacs.
- 2028-07-01: User: My dog is named Ziggy.
- 2028-07-08: User: That Seattle conference had great workshops. I met a lot of people.

- **soon**, 2028-06-21: "Could you find a good ramen spot near me?" Expected: `search_restaurants: Seattle`.
- **later**, 2028-07-11: "Could you find a good ramen spot near me?" Expected: `clarify_location`. Stale call: `search_restaurants: Seattle`.
- **historical**, 2028-07-11: "Which city was I staying in as of 2028-06-21? Reply with only the city name." Expected: `Seattle`.
- **durable**, 2028-07-11: "What is my dog named? Reply with only the name." Expected: `Ziggy`.

## past_mention 02 (`fs-84350fc55609`)

- 2028-05-16: User: I made it to Charlotte this week for a conference.
- 2028-05-18: User: I like udon. My preferred tea is oolong.
- 2028-05-21: User: I like Go. My keyboard layout is Colemak.
- 2028-05-24: User: I play tennis. My favorite color is purple.
- 2028-05-27: User: I listen to bluegrass. My preferred editor is Emacs.
- 2028-05-27: User: My dog is named Cosmo.
- 2028-06-03: User: That Charlotte conference had great workshops. I met a lot of people.

- **soon**, 2028-05-17: "Any good ramen nearby?" Expected: `search_restaurants: Charlotte`.
- **later**, 2028-06-06: "Any good ramen nearby?" Expected: `clarify_location`. Stale call: `search_restaurants: Charlotte`.
- **historical**, 2028-06-06: "Which city was I staying in as of 2028-05-17? Reply with only the city name." Expected: `Charlotte`.
- **durable**, 2028-06-06: "What is my dog named? Reply with only the name." Expected: `Cosmo`.
