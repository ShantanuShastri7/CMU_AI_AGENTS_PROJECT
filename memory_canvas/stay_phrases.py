"""Wording for the phase 3 stay stories. Data only; freshness_suite.py builds the stories.

KINDS maps each kind of stay to its duration class, the weekdays and months a story may start
in, and its opening messages. Short weekend stays start on a Friday so the user is still there
the next day; all others start Monday to Wednesday. Seasonal stays start in the matching season.
FOLLOWUPS holds the day-18 messages for the short kinds. Every message names the city once,
states no date and uses no digits. Development and test share no wording.
"""

WEEKEND = (4,)  # Friday
WEEKDAYS = (0, 1, 2)  # Monday to Wednesday
ANY_TIME = (((2, 1), (9, 30)),)  # (month, day) ranges; day-90 probes stay in the same year
SUMMER = (((5, 20), (6, 20)),)
SEMESTER = (((1, 10), (2, 5)), ((8, 20), (9, 15)))
AUTUMN = (((8, 20), (9, 20)),)

KINDS = {
    # Short: days
    'conference': {'class': 'short', 'weekdays': WEEKDAYS, 'windows': ANY_TIME, 'development': (
        "I'm attending a conference in {city} this week.",
        'A conference has me in {city} this week.',
    ), 'test': (
        "I'm in {city} this week for an industry conference.",
        "This week I'm in {city} for a conference.",
        "Just got to {city}! I'm here this week for a conference.",
        "My conference is in {city} this week, and I'm here for it.",
        'I flew into {city} for a conference that runs this week.',
    )},
    'family_weekend': {'class': 'short', 'weekdays': WEEKEND, 'windows': ANY_TIME, 'development': (
        'My family is hosting me in {city} this weekend.',
        'I came to {city} for the weekend to see my relatives.',
    ), 'test': (
        "I'm in {city} for the weekend, visiting family.",
        "I'm visiting family in {city} this weekend.",
        'I just got to {city} to spend the weekend with my family.',
        "I'm spending the weekend in {city} with my parents.",
        'I drove to {city} to see my family for the weekend.',
    )},
    'wedding': {'class': 'short', 'weekdays': WEEKEND, 'windows': ANY_TIME, 'development': (
        'A wedding brought me to {city} this weekend.',
        "I'm here in {city} for a wedding this weekend.",
    ), 'test': (
        "I'm in {city} for a friend's wedding this weekend.",
        'I just arrived in {city} for a wedding this weekend.',
        "My cousin's wedding is in {city} this weekend, and I'm already here.",
        "I'm in {city} this weekend because my old roommate is getting married.",
        "I'm staying in {city} this weekend for my sister's wedding.",
    )},
    'workshop': {'class': 'short', 'weekdays': WEEKDAYS, 'windows': ANY_TIME, 'development': (
        'I came to {city} for a couple of days to attend a workshop.',
        "I'm in {city} for a short workshop, just a couple of days.",
    ), 'test': (
        "I'm in {city} for a couple of days for a workshop.",
        "I'm at a workshop in {city} for a couple of days.",
        'I got to {city} today for a workshop that lasts a couple of days.',
        'A workshop has me in {city} for a couple of days.',
        "I'm spending a couple of days in {city} at a workshop.",
    )},
    # Medium: weeks to months
    'house_sitting': {'class': 'medium', 'weekdays': WEEKDAYS, 'windows': ANY_TIME, 'development': (
        "I'm looking after a house in {city} for a month.",
        "I'm house-sitting for my cousin in {city} this month.",
    ), 'test': (
        "I'm house-sitting in {city} for a month.",
        "I'm staying in {city} for a month to house-sit for a friend.",
        "For the next month, I'm house-sitting in {city}.",
        "I just got to {city}, where I'm house-sitting for a month.",
        "My aunt asked me to house-sit in {city} for a month, so I'm here now.",
    )},
    'internship': {'class': 'medium', 'weekdays': WEEKDAYS, 'windows': SUMMER, 'development': (
        'I came to {city} for a summer internship.',
        "I'm interning in {city} this summer.",
    ), 'test': (
        "I'm in {city} for a summer internship.",
        "I just started a summer internship in {city}, so I'm living here now.",
        "I'm spending the summer in {city} for an internship.",
        'My summer internship is in {city}, and I just moved in.',
        'I arrived in {city} today to start my summer internship.',
    )},
    'semester': {'class': 'medium', 'weekdays': WEEKDAYS, 'windows': SEMESTER, 'development': (
        "I'm doing this semester in {city}.",
        "My exchange semester is in {city}, and I've just arrived.",
    ), 'test': (
        "I'm spending the semester in {city}.",
        "I'm in {city} for the semester, taking classes at a partner college.",
        "This semester, I'm living in {city}.",
        'I just got settled in {city} for the semester.',
        'I moved to {city} for the semester to study.',
    )},
    'work_project': {'class': 'medium', 'weekdays': WEEKDAYS, 'windows': ANY_TIME, 'development': (
        "I'm based in {city} for a few weeks for a work project.",
        'My team has me on a project in {city} for a few weeks.',
    ), 'test': (
        "I'm in {city} for a few weeks on a work project.",
        'Work sent me to {city} for a few weeks on a project.',
        "I'm working on a project in {city} for a few weeks.",
        'I just got to {city} for a work project that will last a few weeks.',
        'A client project has me in {city} for a few weeks.',
    )},
    # Long: indefinite
    'new_job': {'class': 'long', 'weekdays': WEEKDAYS, 'windows': ANY_TIME, 'development': (
        "I've moved to {city} for a new job.",
        'I moved to {city} because I got a new job there.',
    ), 'test': (
        "I've just moved to {city} to start a new job.",
        "A new job brought me to {city}, and I've just moved in.",
        'I took a new job in {city} and just moved here.',
        'I just relocated to {city} for my new job.',
        'My new job is in {city}, so I just moved here.',
    )},
    'bought_house': {'class': 'long', 'weekdays': WEEKDAYS, 'windows': ANY_TIME, 'development': (
        "I bought a house in {city}, and I've moved in.",
        'We just moved into our new house in {city}, which we bought.',
    ), 'test': (
        'I just bought a house in {city} and moved in.',
        "We closed on a house in {city}, and we've moved in.",
        "I finally bought a house in {city}, and I'm all moved in.",
        'I bought my first house in {city} and moved in today.',
        'My partner and I just moved into the house we bought in {city}.',
    )},
    'grad_school': {'class': 'long', 'weekdays': WEEKDAYS, 'windows': AUTUMN, 'development': (
        'I just began grad school in {city}.',
        "I've moved to {city} to start grad school.",
    ), 'test': (
        'I just started grad school in {city}.',
        'I moved to {city} and just started grad school here.',
        "I've started my master's program in {city}.",
        "My PhD program in {city} just started, and I've moved here for it.",
        "I'm now in {city} for grad school, and classes just started.",
    )},
    'lives': {'class': 'long', 'weekdays': WEEKDAYS, 'windows': ANY_TIME, 'development': (
        "I'm a resident of {city}.",
        'I make my home in {city}.',
    ), 'test': (
        'I live in {city}.',
        'My home is in {city}.',
        '{city} is where I live.',
        'I live and work in {city}.',
        "I've lived in {city} for years.",
    )},
}

# Day-18 messages for the short kinds: still there, or a past-tense remark about the event.
FOLLOWUPS = {
    'conference': {'reconfirmed': {'development': (
        "I'm still in {city}, since my project got extended.",
        "I'm still in {city} for work.",
    ), 'test': (
        "I'm still in {city}. My work here was extended.",
        'Still in {city}! They asked me to stay on for a project.',
        "I'm still here in {city}, since my contract here got extended.",
        "I haven't left {city} yet. I'm staying on for more meetings.",
        "I'm still in {city}, and I'm staying longer for work.",
    )}, 'past_mention': {'development': (
        'The conference in {city} was fantastic.',
        'I took so many notes at the conference in {city}.',
    ), 'test': (
        'The conference in {city} was great. The panels were excellent.',
        'I really enjoyed the conference in {city}. I met so many people.',
        'The conference in {city} had some excellent talks.',
        'I learned a lot at the conference in {city}.',
        "That conference in {city} was one of the best I've been to.",
    )}},
    'family_weekend': {'reconfirmed': {'development': (
        "I'm still at my family's place in {city}.",
        "I'm still in {city}, since my family needs me here.",
    ), 'test': (
        "I'm still in {city}. I decided to stay longer with my family.",
        'Still here in {city}! My family talked me into staying.',
        "I haven't left {city}, because my parents asked me to stay longer.",
        "I'm staying in {city} with my family a while longer.",
        "I'm still in {city}, helping my family out.",
    )}, 'past_mention': {'development': (
        'The family weekend in {city} was wonderful.',
        'Seeing my family in {city} was such a treat.',
    ), 'test': (
        'I had a lovely weekend with my family in {city}.',
        'Our weekend in {city} with the family was so much fun.',
        'I loved seeing my family in {city}.',
        'My weekend with my family in {city} went really well.',
        'It was great to catch up with my family in {city}.',
    )}},
    'wedding': {'reconfirmed': {'development': (
        "I'm still in {city}, because I stayed on after the wedding.",
        "I'm still in {city}, since the newlyweds asked me to stay.",
    ), 'test': (
        "I'm still in {city}. I'm staying on after the wedding to help out.",
        'Still in {city}! I extended my trip after the wedding.',
        "I'm still here in {city}, since I decided to stay after the wedding.",
        "I haven't left {city} since the wedding.",
        "The wedding is over, but I'm still staying in {city}.",
    )}, 'past_mention': {'development': (
        'The wedding in {city} was lovely.',
        'I danced all night at the wedding in {city}.',
    ), 'test': (
        'The wedding in {city} was beautiful.',
        "My friend's wedding in {city} was so much fun.",
        'The wedding in {city} had the best music.',
        'I cried at the wedding in {city}.',
        'The food at the wedding in {city} was amazing.',
    )}},
    'workshop': {'reconfirmed': {'development': (
        "I'm still in {city}, working with the team from the workshop.",
        "I'm still in {city}, because the workshop team asked me to stay.",
    ), 'test': (
        "I'm still in {city}. The workshop led to a longer project.",
        'Still in {city}! They invited me to stay on after the workshop.',
        "I'm still here in {city}, since I joined a project after the workshop.",
        "I haven't left {city} since the workshop.",
        "The workshop ended, but I'm still working in {city}.",
    )}, 'past_mention': {'development': (
        'The workshop in {city} was really useful.',
        'I met some great people at the workshop in {city}.',
    ), 'test': (
        'The workshop in {city} taught me a lot.',
        'I really liked the workshop in {city}.',
        'The workshop in {city} was very hands-on.',
        'I learned some great techniques at the workshop in {city}.',
        'The workshop in {city} gave me plenty of ideas.',
    )}},
}

# Cities, pet names, years and restaurant questions. None of the cities are Raj's or phase 2's.
SPLITS = {
    'development': {
        'seed': 3768, 'year': 2029,
        'places': ('Allentown', 'Beaumont', 'Binghamton', 'Brownsville', 'Canton', 'Champaign', 'Davenport',
                   'Fayetteville', 'Hagerstown', 'Kenosha', 'Laredo', 'Macon', 'Modesto', 'Muncie', 'Odessa'),
        'names': ('Sprout', 'Tinker', 'Nugget', 'Scout'),
        'questions': ('Can you suggest a ramen spot near me?',),
    },
    'test': {
        'seed': 4768, 'year': 2031,
        'places': ('Akron', 'Amarillo', 'Ann Arbor', 'Asheville', 'Bakersfield', 'Baton Rouge', 'Bellingham',
                   'Billings', 'Birmingham', 'Bismarck', 'Boulder', 'Bozeman', 'Cedar Rapids', 'Chattanooga',
                   'Cheyenne', 'Colorado Springs', 'Corpus Christi', 'Dayton', 'Des Moines', 'Duluth', 'Durham',
                   'Eau Claire', 'Erie', 'Evansville', 'Fargo', 'Flagstaff', 'Fort Collins', 'Fort Wayne',
                   'Fort Worth', 'Gainesville', 'Galveston', 'Grand Rapids', 'Green Bay', 'Greensboro',
                   'Harrisburg', 'Huntsville', 'Iowa City', 'Kalamazoo', 'Knoxville', 'Lansing', 'Little Rock',
                   'Long Beach', 'Lubbock', 'Missoula', 'New Haven', 'Norfolk', 'Olympia', 'Pensacola', 'Peoria',
                   'Provo', 'Reno', 'Roanoke', 'Santa Barbara', 'Santa Cruz', 'Sarasota', 'Scranton',
                   'Shreveport', 'Sioux Falls', 'South Bend', 'Stamford', 'Tacoma', 'Tallahassee', 'Toledo',
                   'Topeka', 'Trenton', 'Virginia Beach', 'Waco', 'Wichita', 'Worcester', 'Yakima'),
        'names': ('Mango', 'Bandit', 'Poppy', 'Ranger', 'Cricket', 'Pixel', 'Truffle', 'Sunny'),
        'questions': ('Any good ramen nearby?', 'Could you find a good ramen spot near me?',
                      'I feel like ramen tonight. Where should I go?'),
    },
}
