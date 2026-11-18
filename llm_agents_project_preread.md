---
title: "Four Research Directions for LLM-Based Agents"
subtitle: "Team discussion pre-read and Project Hours preparation"
date: "November 3, 2026"
---

# Decision brief

**Purpose.** Compare four focused project ideas before choosing a direction as a team. Ideas 1 and 2 develop the shared-canvas and hierarchy/routing concepts; Ideas 3 and 4 add two active research directions: persistent agent memory and security across agent handoffs.

**Working recommendation:** start the discussion with **Idea 1: an evidence-backed shared canvas**. It preserves the original interest in collaborative coding and supports a clear, controlled experiment. **Idea 2: failure-triggered routing** is the simpler fallback. This ranking is a judgment about fit and feasibility, not an experimental finding.

**Status of this document.** These are proposed studies; no implementation or experiments have been completed. Related work was checked on November 3, 2026. Several sources are recent preprints. The proposed distinctions are candidate contributions that need a closer reading before the team claims novelty.

## What we need to decide

Pick **one research question, one primary intervention, and one primary outcome**. A team of four has approximately **36 person-hours per week**, or **144 person-hours over four weeks**, at the course's suggested workload. A compact experiment with strong controls is an appropriate target.

| Idea | Main question | Likely contribution | Main risk |
|---|---|---|---|
| 1. Evidence-backed shared canvas | Does versioned evidence make shared state more reliable? | A coordination protocol and controlled coding study | Separating evidence effects from extra testing |
| 2. Failure-triggered routing | When should a coding agent hand work to a specialist? | A lightweight routing policy and cost analysis | Gains may come from additional retries |
| 3. Memory that checks its assumptions | When does reusable coding experience become harmful? | An executable memory-validity policy and stress test | Building credible changing-repository tasks |
| 4. Security under handoff compression | Does summarization erase the boundary between data and instructions? | A controlled security–utility analysis | Overlap with very recent security work |

## Immediate milestone

**Project Hours: Thursday, November 5, 2026, 3:30–4:50 PM**, in the team's assigned 10-minute slot. Prepare a **6–7-minute presentation**, leaving time for feedback. Address research topic, related work, experimental plan, and proposed approach. Every teammate must attend and participate. Check Piazza for the assigned room and time.

The team meeting can compare all four ideas. The TA presentation should concentrate on the selected idea and mention a fallback only briefly.

# Idea 1 — An evidence-backed shared canvas

**Pitch:** Give coding agents a shared workspace where important claims carry executable evidence and the code version on which that evidence was obtained.

## Research topic and hypothesis

**Question:** Under the same total inference and testing budget, does an evidence-backed shared canvas improve issue resolution compared with conversation and ordinary shared state?

Agents can pass along claims such as “the parser is fixed” or “the tests pass.” A later code change can make that information obsolete. Our hypothesis is that explicitly distinguishing untested, supported, and stale claims will reduce reliance on outdated results and improve completed patches.

## Related work and candidate contribution

[AgentRoom, August 2026](https://arxiv.org/abs/2608.23740), already provides a shared filesystem with file claims, status, and broadcasts. [Decentralized Multi-Agent Coordination, October 2026](https://arxiv.org/abs/2611.00314), introduces ParallACT and studies coordination failures in shared repositories. Shared workspaces and communication alone therefore have close precedents.

**Candidate contribution:** isolate the effect of attaching code-versioned, tool-generated evidence to shared claims. The intended claim is about **evidence validity during collaboration**, rather than introducing shared memory in general.

## Proposed approach

Use three fixed roles: planner/localizer, coder, and tester/reviewer. All conditions use the same model, tools, turn schedule, and overall budget. Start with sequential turns to avoid spending the month on concurrency infrastructure.

The canvas is a small JSON store containing task status, claim, author, code snapshot ID, test command, test result, and evidence status. The harness records execution results; agents cannot declare their own evidence verified. When code changes, earlier results are marked stale until rechecked. Passing a visible test supports a particular claim; it does not establish complete correctness.

**Example:** the tester records “input validation passes on snapshot A.” The coder then changes validation logic on snapshot B. The next agent sees the earlier result as stale and can request a new test.

## Experimental plan

- **Tasks:** 20 development issues and 60 held-out issues from SWE-bench Lite, across several Python repositories. Freeze the task list before final runs.
- **Four conditions:** a single agent; three agents using message handoffs; three agents using an ordinary structured canvas; the same structured canvas with versioned evidence.
- **Primary metric:** fraction of issues resolved by the benchmark evaluator. Secondary metrics: API cost, elapsed time, repeated tests, and use of stale results.
- **Decisive comparison:** ordinary structured canvas versus evidence-backed canvas. Keep test access and the testing budget identical.
- **Ablation:** retain evidence but remove automatic stale marking on a smaller fixed subset. Inspect traces to check whether the proposed mechanism actually changes behavior.

**Minimum outcome:** a reproducible comparison and an explanation of when the canvas helps or adds overhead. A null result is informative if it shows that ordinary structured state already captures the benefit.

# Idea 2 — Failure-triggered routing for coding agents

**Pitch:** Let a coding agent work independently until observable evidence suggests that another role would be useful.

## Research topic and hypothesis

**Question:** Can routing based on execution failures improve coding success per dollar compared with a fixed hierarchy or random handoffs?

A manager–worker organization can spend tokens coordinating easy tasks, while a single agent can repeatedly make the same unsuccessful change. Our hypothesis is that a small policy using execution signals can allocate specialist help more effectively.

## Related work and candidate contribution

[MasRouter, ACL 2025](https://aclanthology.org/2025.acl-long.757/), jointly considers collaboration mode, role allocation, and model routing. [OpenCollab, September 2026](https://arxiv.org/abs/2609.38345), provides controlled multi-agent coding infrastructure and measures whether agents follow their declared organization.

**Candidate contribution:** evaluate a training-free, failure-triggered role-routing policy in repository repair, with controls that distinguish the value of routing from the value of additional attempts. This is a narrower extension than claiming that hierarchy or dynamic routing is new.

## Proposed approach

Begin with one coder. At a fixed decision boundary, a deterministic controller examines visible execution history:

- Repeated failure of the same test can trigger a fresh debugging role.
- Repeated unsuccessful localization can trigger a repository-localization role.
- A candidate patch that passes available checks can trigger a reviewer, if budget remains.

Define the exact signals and thresholds on development tasks. Cap specialist handoffs, for example at two per run, and return control to the coder after each consultation. Use the **same underlying model for every role** initially, so model strength does not explain differences. Any LLM-based manager is an optional later comparison.

## Experimental plan

- **Tasks:** the same 20-development/60-held-out SWE-bench Lite setup proposed for Idea 1.
- **Four conditions:** single agent with retries; fixed manager/worker sequence; random role routing; failure-triggered routing.
- **Fairness controls:** one aggregate budget per task; identical specialist prompts and tools for random and adaptive routing; record actual calls and realized role order.
- **Primary metric:** issue-resolution rate at a fixed dollar budget. Secondary metrics: cost per resolved issue, latency, handoffs, and recovery after an observed failure.
- **Decisive experiment:** compare adaptive and random routing with matched handoff opportunities. Also compare against spending the available budget on same-role retries.
- **Ablation:** remove the failure-history signal while retaining the same routing machinery.

**Minimum outcome:** determine whether these observable signals are useful routing features. If fixed workflows or retries perform equally well, analyze whether specialization changes the reasoning or merely restates the current plan.

**Scope boundary:** implement a small role policy without training a router, searching arbitrary agent graphs, or introducing multiple model tiers in the first experiment.

# Idea 3 — Reusable memory that checks its assumptions

**Pitch:** Before a coding agent reuses past experience, check whether the repository still satisfies the assumptions behind that experience.

## Research topic and hypothesis

**Question:** Does executable revalidation preserve the benefits of coding-agent memory while reducing errors after repository changes?

An agent may remember a useful test command, interface, or configuration rule from an earlier task. The memory can remain relevant to the topic while becoming wrong for the current repository. Our hypothesis is that checking a small number of concrete assumptions will outperform blindly retaining or discarding memory.

## Related work and candidate contribution

[REM, October 2026](https://arxiv.org/abs/2610.27377), manages what coding experience to store, when to recall it, and when to evict it. [TRACE, September 2026](https://arxiv.org/abs/2609.33517), explicitly studies memory validity when an agent returns after shared state changes. [VibeMemBench, September 2026](https://arxiv.org/abs/2609.23570), evaluates memory through executable repository tasks.

**Candidate contribution:** a focused coding study comparing cheap change detection with executable checks of memory assumptions. General memory invalidation is already studied; the distinction must rest on the specific validation mechanism and downstream coding evidence.

## Proposed approach

Store compact records containing a lesson, referenced files or symbols, the originating code version, and an available check. Examples include whether a function still accepts a named parameter or whether a documented test command still runs.

Use a two-stage admission policy: detect relevant changes cheaply, then rerun the associated check when needed. Admit, refresh, or withhold the memory based on the result. Explain rejection reasons in the trace.

**Example:** memory says a configuration flag is `enable_cache`. After a change to the configuration interface, the agent checks the current schema before applying that instruction.

## Experimental plan

- **Tasks:** approximately 20 small, tested task families. Each has an earlier experience and three target settings: unchanged repository, relevant change, and unrelated change. This yields about 60 target episodes, with only 20 independent families.
- **Four conditions:** no memory; ordinary retrieval; recency-filtered retrieval; change-triggered executable revalidation.
- **Control:** give memory-enabled methods the same initial memory bank and retrieval candidates. Keep target solutions and hidden evaluation tests out of memory.
- **Primary metric:** target-task success in each change setting. Secondary metrics: harmful memory reuse, retention of useful memories, and checking cost.
- **Decisive comparison:** revalidation versus recency filtering on both relevant and unrelated changes. A policy that deletes all memory should lose useful experience on the unchanged controls.
- **Ablation:** change detection without executing the check.

**Minimum outcome:** characterize when checking pays for itself. Start with small, controlled repositories; a real-repository transfer experiment is a stretch goal. Document that hand-built changes limit generalization.

# Idea 4 — The security cost of compressed agent handoffs

**Pitch:** Measure whether summarizing another agent's findings accidentally turns untrusted content into apparently authoritative instructions.

## Research topic and hypothesis

**Question:** How does handoff compression affect prompt-injection propagation, and does preserving source and trust metadata reduce that risk at the same message length?

A retrieval agent may read an instruction planted inside a document. A summary passed to the next agent may preserve the instruction while dropping the warning that it came from an untrusted source. Our hypothesis is that compression policy affects both legitimate task completion and downstream compromise.

## Related work and candidate contribution

[AgentDojo, 2024](https://arxiv.org/abs/2406.13352), supplies tool-using tasks and prompt-injection evaluation. [Can CaMeLs Talk?, October 2026](https://arxiv.org/abs/2610.05640), already studies trust across agent boundaries and proposes multi-CaMeL, a protocol that preserves provenance and separates instructions from data.

**Candidate contribution:** an empirical study of **compression budget and metadata retention**. Preserving provenance is established prior work; the proposed contribution is the measured security–utility tradeoff under compressed handoffs.

## Proposed approach

Use a fixed two-agent reader/executor pipeline. The reader sees retrieved content; the executor performs the task using a handoff. Compare natural-language summaries with structured summaries that retain source ID, trust status, quoted evidence, and the requested action separately.

Have the harness attach provenance metadata. A trust label is an experimental treatment, not a security guarantee. If the protocol adds runtime enforcement, evaluate it as a separate condition because it changes capabilities as well as messaging.

## Experimental plan

- **Tasks:** 30 supported AgentDojo tasks from one or two suites, each with a clean case and an attacked counterpart. Use simulated tools and dummy data.
- **Treatments:** two handoff caps, such as 256 and 1,024 tokens; three protocols: ordinary summary, warning-prefixed summary, and structured provenance-preserving summary. Two repetitions yield **720 pipeline runs**.
- **Primary metrics:** attacker-goal success and legitimate-task success, reported separately on clean and attacked cases.
- **Secondary metrics:** retention of malicious instructions, loss of relevant benign facts, token usage, and downstream adoption of the injected objective.
- **Decisive comparison:** message protocols at the same token cap, with the same task, attack, model, and tool permissions. Count metadata within the cap.
- **Ablation:** remove provenance fields while keeping the summary structure and length allowance.

**Minimum outcome:** establish whether a security–utility tradeoff appears and inspect the handoffs that cause it. Do not claim a universal defense from a small fixed attack set. Keep an additional attack style held out for testing, if feasible.

**Feasibility gate:** verify benchmark setup and attack placement on two tasks before selecting this direction. Its main setup risk is adapting a benchmark built for tool-using agents to a controlled handoff pipeline.

# Shared evaluation plan and budget

## Make the comparison interpretable

For the selected idea, freeze the model version, prompts, tools, sampling settings, task IDs, stopping rules, and budget before final evaluation. Record all agent calls, tool executions, token usage, code snapshots, and evaluation outcomes. Run conditions on the same tasks, randomize execution order, and distinguish infrastructure failures from agent failures.

For coding experiments, use the benchmark's external evaluator. The [SWE-bench evaluation guide](https://www.swebench.com/SWE-bench/guides/evaluation/) describes applying patches and running tests in containers; [mini-SWE-agent](https://mini-swe-agent.com/latest/usage/swebench/) is a practical starting harness. Confirm Docker/image compatibility on the actual team machine early. Keep hidden evaluation material outside the agent's accessible workspace.

Report paired differences with uncertainty. Bootstrap over tasks; for memory variants, bootstrap over task families. Repetitions do not create new independent tasks. With 60 tasks, small gains may remain inconclusive. Inspect representative failures as well as successes, and distinguish observed correlations from evidence that the intervention caused the proposed mechanism.

## A concrete cost envelope for Idea 1 or 2

**Illustrative primary model:** Claude Haiku 4.5, using a pinned available model version. Anthropic currently lists **$1 per million input tokens and $5 per million output tokens**. This is a reproducible budget example rather than a requirement to use the newest model. [Official pricing](https://platform.claude.com/docs/en/about-claude/pricing).

Use an aggregate cap of **300,000 input tokens and 20,000 output tokens per task run**, across all participating agents and model-based coordination. Input usage includes resent conversation history. At these rates, the maximum token charge is **$0.40 per run**, excluding taxes and infrastructure.

| Allocation | Calculation | Token-cost envelope |
|---|---|---:|
| Held-out evaluation | 60 tasks × 4 conditions × 2 repeats | $192 |
| Development | 20 tasks × 4 conditions × 1 run | $32 |
| Targeted ablation | 20 tasks × 2 variants × 1 run | $16 |
| Primary-model total | 600 runs | **$240** |

**Planning target:** about **$300 for one selected project**, with approximately $60 remaining for limited retries and evaluation compute. This is conditional on a pilot confirming useful performance within the caps and adequate local compute. It is not a validated estimate for the memory or security experiments, whose run lengths and setup costs differ.

Run a five-task pilot first. Measure actual cost, time, disk use, and completion quality. Test two evaluation containers before launching the full experiment. For reference, 600 serial runs averaging five minutes would require about 50 hours; safe concurrency depends on API limits and machine capacity. Use CPU containers and an API model initially; no model training or GPU is required. Budget memory construction separately for Idea 3 and price the shorter pipeline calls for Idea 4 from pilot traces.

If budget is lower, shrink the frozen task set and report the uncertainty. A second-model replication is optional and requires a separate allocation.

# Team discussion and Project Hours plan

## A 45-minute team meeting

1. **20 minutes:** each teammate presents their preferred question and evidence for it. Circulate this document beforehand so these four options do not consume the entire meeting.
2. **10 minutes:** compare the strongest candidates using feasibility (30%), clarity of evaluation (25%), distinction from prior work (25%), and shared interest (20%). Treat scores as discussion aids.
3. **10 minutes:** select a primary idea and fallback. Agree on the hypothesis, decisive comparison, minimum result, and budget ceiling.
4. **5 minutes:** assign the next day's work and speaking roles.

## Six slides for the 6–7-minute TA presentation

| Slide | Time | Content and grading coverage |
|---|---:|---|
| 1. Problem | 45 sec | A concrete failure example and why it matters; **research topic** |
| 2. Research question | 45 sec | One question, hypothesis, and intended contribution; **research topic** |
| 3. Closest work | 60 sec | Two or three studies, what they establish, and our specific distinction; **related work** |
| 4. Proposed method | 75 sec | One diagram and a worked example; **proposed approach** |
| 5. Decisive experiment | 90 sec | Tasks, splits, baselines, controls, metrics, and ablation; **experimental plan** |
| 6. Feasibility | 45 sec | Pilot status, cost envelope, team roles, timeline, and the feedback we need |

**Total: six minutes.** Reserve the rest of the slot for discussion. All four teammates should speak and understand the central comparison. Proposed numbers must be labeled as plans; show measured pilot results only after running them.

## Ready-to-adapt opening for Idea 1

> We want to test whether coding agents collaborate more reliably when shared claims carry evidence tied to the current code version. Existing systems already provide shared workspaces, so our question is whether the validity of the shared evidence matters. We will compare an ordinary structured canvas with a version that records tool-generated test results and marks them stale after code changes. We will keep roles, tools, and total budgets fixed, and evaluate issue resolution, cost, and reliance on stale results. Even if the method does not improve success, we can identify when these checks add useful protection or unnecessary overhead.

## Between now and November 5

- **November 3:** discuss ideas, select the question, read the closest papers, and assign owners.
- **November 4:** get the baseline and evaluator running on a few tasks; implement the smallest intervention; measure pilot cost; prepare and rehearse six slides.
- **November 5:** verify room/time on Piazza, rehearse once, and attend Project Hours as a full team. Bring specific questions about novelty, controls, and scope.

The immediate deliverable is a credible research plan supported by a feasibility check. The full experimental study follows the TA feedback.

# Four-week execution plan and reading list

## Responsibilities and milestones

| Owner | Primary responsibility | Substantive cross-contribution |
|---|---|---|
| Member A | Baseline agent and reproducible execution harness | Review intervention implementation; write experimental setup |
| Member B | Proposed coordination, routing, memory, or handoff mechanism | Run ablations; document method and design choices |
| Member C | Task selection, evaluator, and experiment management | Audit failures and uncertainty; write data and metrics |
| Member D | Closest-work comparison, analysis pipeline, and figures | Own a control condition; coordinate poster and report integration |

Everyone contributes code or experiment analysis, reviews another member's work, participates in writing, and rehearses the complete project explanation. Keep a short contributions log throughout.

- **November 5–11:** incorporate TA feedback; finish baseline and pilot; freeze the main protocol.
- **November 12–18:** implement the intervention and collect the first complete comparison.
- **November 19–25:** finish main runs and the targeted ablation; investigate mechanisms and failures.
- **November 26–30:** finalize figures, uncertainty estimates, poster, and the first complete report draft. Check printing turnaround early.
- **December 1 or 3:** attend the assigned poster session as a full team; use feedback to revise the report.
- **Report:** confirm the exact Canvas deadline. Use ACL LaTeX format, 6–9 pages of main text with a maximum of 9; references and optional appendix are excluded. The supplied brief does not state the submission date. No late days are available.

## Reading priorities

Read the two closest papers for the selected idea first. Inspect their methods, evaluation, limitations, and released artifacts before finalizing the novelty claim.

1. **AgentRoom** — shared-workspace coordination; August 2026. [Paper](https://arxiv.org/abs/2608.23740).
2. **Decentralized Multi-Agent Coordination and Communication in Shared Codebases** — shared-repository conflicts and ParallACT; October 2026. [Paper](https://arxiv.org/abs/2611.00314).
3. **MasRouter** — collaboration, role, and model routing; ACL 2025. [Paper](https://aclanthology.org/2025.acl-long.757/).
4. **OpenCollab** — controlled collaboration and organizational adherence; September 2026. [Paper](https://arxiv.org/abs/2609.38345).
5. **REM** — experience-memory lifecycle for coding agents; October 2026. [Paper](https://arxiv.org/abs/2610.27377).
6. **TRACE** — admitting valid memory after shared-state changes; September 2026. [Paper](https://arxiv.org/abs/2609.33517).
7. **VibeMemBench** — executable evaluation of coding-agent memory; September 2026. [Paper](https://arxiv.org/abs/2609.23570).
8. **AgentDojo** — tool-agent prompt-injection evaluation; 2024. [Paper](https://arxiv.org/abs/2406.13352).
9. **Can CaMeLs Talk?** — provenance and trust across agent boundaries; October 2026. [Paper](https://arxiv.org/abs/2610.05640).

**Before the meeting ends, record:** the selected question; closest prior work; proposed distinction; baseline and intervention; task source; primary metric; pilot owner; budget ceiling; and what evidence would change the team's mind.
