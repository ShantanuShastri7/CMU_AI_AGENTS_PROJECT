# Phase 4 design flaws, written before any test result existed

Committed before the freeze and before the first test call, while development was running, so that
this list could not be shaped by the results. `RESULTS.md` repeats it, and marks anything found later.

1. **The fixes come from errors on Raj's test stories, and the fresh stories share their wording.** E1's
   sentence describes exactly what these stories contain: trips with dates. This tests the fixes on new
   stories of the same kind. It does not show that they help with other kinds of memory.
2. **The fixes target dated records.** R1 pins only records with both dates. Neither fix helps with stays
   that have no end date, which phase 3 was about.
3. **Pinning can bring back a plan that has changed.** If the user leaves early or a plan becomes
   uncertain, the original dates can still cover the question date. The do-no-harm tests check for more
   stale calls and worse recall, but only in these ten scenarios and two kinds of recall question.
4. **Pinned records use up slots.** With up to 4 of the 8 slots pinned, other memories can be left out.
   The two recall questions are the only check for this. Neither is asked while a trip is on, so they do not
   show what pins push out.
5. **This is not a full factorial design.** K32 runs only with E0, and the 2,400-byte store runs only with
   R0. Results for R1 at 2,400 bytes, or for K32 with E1, are unknown.
6. **R1 changes two things at once:** the pin and the order of ties. Their separate effects are not measured.
7. **R0 depends on how the extractor names things.** Its ties are alphabetical, so different
   key names could make it better or worse by chance. The size of R1's gain over R0 depends on that too.
8. **The timelines are short,** with 6 or 7 messages each. Real archives are larger, so what is
   cut off, and what the fixes gain, could be very different.
9. **R2 uses the planner as it is.** Its terms replace the question instead of being added to it. It
   also chooses the mode, so a difference could come from either. A better planner prompt might do better,
   but none was tried.
10. **The main error-cause definition fits E1.** It needs the city and dates in one record, which is what
    E1 asks for. Fewer extraction errors under it partly means that E1 was followed. The second
    definition, which accepts a trip split over one message, and the accuracy results do not have
    this problem.
11. **The ten scenarios are equally common,** which is not how real users behave. Overall accuracy depends
    on this mix.
12. **The labels follow the suite's rules.** For example, after a trip the right action is to ask, even
    though a person might assume the user is back home.
13. **Each config ran once, one after another, over a few hours.** If Sail's behaviour changed during that time,
    part of a difference could come from when a config ran. Only R0+E0 and R1+E1 have replicates, run at the end.
14. **Extraction ran once per prompt.** This makes every comparison under the same prompt fair, but how much
    results would change with another extraction run was not measured. For E1 vs E0, that is part of
    the difference.
15. **The stale-call test and its difference measure slightly different things.** The test uses whether a
    timeline had any stale call. The difference uses the rate over probes. They can disagree.
16. **Recall questions are easy and similar.** They have two fixed wordings, both answered from simple facts, so
    they cannot detect every way the fixes could hurt other questions.
17. **One model on one host,** with the phase 2 settings. Other models may extract and read differently.
