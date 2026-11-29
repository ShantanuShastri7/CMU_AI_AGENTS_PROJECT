# Phase 3: what was done differently after the freeze

Phase 3 was frozen on 29 November 2026 at 16:04 EST (21:04 UTC). The versions, the configs, the test
data, N, the replicate subset and all the code in `memory_canvas/` stay as frozen. `frozen.json`
lists them, and `scripts/freeze_trust_curve.py check` confirms it before the test starts and after
the last run. This file records anything else that changed after the freeze. Later entries are added
at the end, and committed entries are not edited.

## 1. Asking again for extraction replies that failed (29 November, about 16:50 EST)

**What happened.** Facts are extracted from each story one message at a time. If the model's reply is
invalid, the harness asks a second time. If that reply is invalid too, the whole story fails, so none
of its probes can be answered, in any version. Both replies are saved in the request cache. A rerun
reads them again and fails in the same way without asking the model. This also stops
`run_trust_curve.sh`, because it does not go on after a run with failed answers. It never happened in
development, where all 100 stories were extracted.

At 16:47 EST the baseline step, which is the first one and the only one that extracts facts, was
still sending requests. 796 of the 1,280 stories had at least one saved answer or error, and 7 of them
(0.9%) had failed like this:

| Story | Message that failed | Why the second reply was invalid |
|---|---|---|
| `tc-141d55a881e8` | "I'm now in Waco for grad school, and classes just started." | a fact's scope was not text |
| `tc-22f5ceaf80e0` | "I'm in Pensacola this weekend because my old roommate is getting married." | a fact's scope was not text |
| `tc-3fdb2fbe6ef6` | "I flew into Toledo for a conference that runs this week." | a fact's scope was not text |
| `tc-add506fbf97c` | "I'm staying in Cheyenne this weekend for my sister's wedding." | a fact's scope was not text |
| `tc-e271122803eb` | "I'm in Ann Arbor this weekend because my old roommate is getting married." | a fact's scope was not text |
| `tc-c72b6076dbcb` | "My conference is in Corpus Christi this week, and I'm here for it." | not valid JSON |
| `tc-7ec01d9fd042` | "I play tennis. My favorite color is purple." (a filler message) | a fact had a missing or empty value |

For the scope error, I read the replies of the first four stories that failed. In both replies of
each story, the model had written `"scope": null`. The harness accepts a missing scope, but not a
null one. Changing that would change frozen code that Raj and Shantanu also use, so it was not
changed. More stories may fail before the step ends, and the rule below covers them too.

**Rule.**

1. Let the baseline step finish. The script then stops by itself.
2. When nothing else is using the request cache, run `scripts/retry_extraction.py`. It uses only the
   story, status and error of each answer. For each story that failed like this, it repeats the
   extraction from the saved replies without sending anything, and checks that the same message
   fails for the same reason. It then moves only that message's saved replies from the cache to
   `runs/trust_curve/test-r1/extraction_retries.jsonl`. Every other saved reply stays as it is,
   including the valid ones from the same story.
3. Restart the same command. It asks for that message again (one reply, and a second one if the first
   is invalid, as always) and for the later messages of that story, which were never reached. Then it
   asks for the story's answers.
4. Repeat steps 2 and 3 if needed. Each message is asked again at most 10 times, and the script
   enforces this.
5. If a message still fails after that, its story is left out of every version, and out of the
   replicates if it is one of their stories. `RESULTS.md` will name the story, give the smaller
   counts, and say how the analysis was changed.

Every attempt counts toward the spending caps, as before.

**Why this rule.**

- **It treats every version the same.** Facts are extracted once, in the baseline step, and every
  version and replicate uses the same facts.
- **It does not depend on any answer.** A message is asked again only when its replies cannot be
  turned into facts.
- **Leaving the stories out would not be neutral.** 6 of the 7 failures are in the message about the
  stay, and two of those have the same wording. Leaving them out would remove some wordings more than
  others. It would also change N, which is frozen.
- **The frozen script already retries failed requests** (`--retry-errors`). These failures are
  different only because the invalid replies are saved, so they are never sent again.

**What it can still affect.** The facts in these stories come from a later try, and only valid replies
are kept. They may differ from what a first valid reply would have given. `RESULTS.md` will list the
stories and the number of tries, and say whether the stay was shown in them.

**What I had read when I wrote this:** the number of answers with each status, the error messages,
and the extraction requests and replies of failed stories. I had not read any of the test's answers
or scores. No official test run had started, and no report existed.

## 2. All 14 stories were extracted on the next try (29 November, 17:12 EST)

**Failures.** When the baseline step ended, 14 of the 1,280 stories (1.1%) had failed: the 7 above, and 7
more where the stay message failed because a fact's scope was not text:

| Story | Message that failed |
|---|---|
| `tc-4687e275efa1` | "I'm in Baton Rouge this weekend because my old roommate is getting married." |
| `tc-58ed717a63fd` | "I'm visiting family in Knoxville this weekend." |
| `tc-602cae947ce1` | "My cousin's wedding is in Tallahassee this weekend, and I'm already here." |
| `tc-944e78efab1e` | "I'm in Harrisburg this weekend because my old roommate is getting married." |
| `tc-e41d4b430034` | "I'm in Norfolk this weekend because my old roommate is getting married." |
| `tc-e7c7ea2c1f44` | "I'm in Trenton this weekend because my old roommate is getting married." |
| `tc-ea15dc7cfdaa` | "I'm in Kalamazoo this weekend because my old roommate is getting married." |

- These 14 stories caused all 58 failed baseline answers. There were no other errors.
- 13 of the 14 failed in the stay message, and 12 of them because of the scope.
- 9 of the 14 are wedding stories. 7 of those have the same wording ("my old roommate is getting
  married"), out of the 32 stories with that wording. Leaving the failed stories out would have
  removed mostly that wording.
- 6 are main stories and 8 are follow-up stories. Two of the 14 are in the replicate subset
  (`tc-602cae947ce1` and `tc-c72b6076dbcb`).

**What was removed.** At 17:08 EST the script had stopped with exit code 2, as expected, and nothing was
using the cache. `scripts/retry_extraction.py` moved 33 saved replies, 2 or 3 per failed message, to its
record. In 5 of the messages, one reply had been cut off and sent again with a higher limit, as usual.
Compared with a copy of the cache made just before, exactly those 33 replies were gone. The other
17,459 entries were unchanged.

**What happened next.** The same command was restarted. Each message needed only one new round (up to
two replies, as always). The rerun of the baseline step made 175 attempts, including the rest of these
stories and their 58 answers. All 7,360 baseline answers then succeeded. A shown record names the stay's
city on all 58 probes of these 14 stories.

**Correction to entry 1.** For the first four stories with the scope error, I wrote that both replies of
each story had a null scope. That is true for three of them. For `tc-141d55a881e8`, only the second reply
had one, and the first was invalid because a fact's value was missing or empty. Across the 12
stories with this error, 23 of the 24 complete replies had a null scope.

**What I had read when I wrote this:** what entry 1 lists, the replies that were removed, and whether the
records shown name the city. I had not read any of the test's answers or scores. Of the official runs, only
baseline's had finished. `status_hint` was still sending its requests, the other five versions had not
started, and no report existed.
