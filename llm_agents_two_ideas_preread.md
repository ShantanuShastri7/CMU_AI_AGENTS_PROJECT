---
title: "Two Research Ideas for Multi-Agent Coding"
subtitle: "Shared evidence and performance-based promotion"
date: "November 3, 2026"
---

# Two ideas at a glance

**Purpose.** A discussion pre-read for a four-person research team preparing for Project Hours on November 5. This version contains only the shared-canvas proposal and a revised second proposal: **three entry-level coding agents whose manager promotes or demotes them based on observed work**.

| Idea | Explain it in one sentence | What the experiment investigates |
|---|---|---|
| 1. Evidence-backed shared canvas | Agents share a task board that distinguishes supported claims from outdated claims. | Whether more trustworthy shared state improves coding outcomes. |
| 2. Agents that earn seniority | Three agents start as juniors; a manager evaluates their contributions and changes their rank and responsibility. | Whether earned authority improves outcomes, and whether seniority wording helps or hurts. |

## The important distinction

**Idea 1 changes what the team knows. Idea 2 changes who the team trusts to lead the next step.** Both use coding tasks with executable evaluation, but they should first be studied independently so any gains can be attributed to one intervention.

For Idea 2, calling a worker “senior” changes its prompt and potentially its behavior. Giving that worker responsibility for integrating other agents' patches changes the workflow. These are separate mechanisms, and the experiment should measure them separately.

The manager is an additional agent: **three workers plus one manager, four agent identities in total**. All three workers begin with the same model and entry-level status. Promotion updates the prompt and assigned responsibility; the initial study changes no model weights and uses no fine-tuning.

## What the team would contribute

- **Idea 1:** a small coordination protocol plus evidence about when code-versioned shared claims improve issue resolution.
- **Idea 2:** a controlled promotion/demotion protocol plus evidence separating earned authority, social rank labels, and arbitrary rank changes.

**Research status.** These are proposed experiments, not completed findings. Relevant literature was searched on November 3, 2026; several recent sources are preprints. Performance-based selection, reputation, organizational hierarchy, and seniority effects already have precedents. The contribution must be the specific controlled study and what it reveals, rather than a claim to invent agent hierarchy.

**Team decision.** Choose one proposal for the main project. With approximately 144 person-hours across four weeks, a single well-controlled study is a practical target. Idea 1 is simpler to isolate; Idea 2 is closer to the proposed workplace-style promotion system and offers richer behavioral analysis.

# Idea 1 — A shared canvas with current evidence

**Plain-language explanation:** agents should be able to distinguish “someone thinks this works” from “this check actually passed on the current code.”

## Research topic

**Question:** Does attaching executable evidence and code versions to a shared task board improve coding-agent collaboration under the same total budget?

Imagine Agent A says the tests pass. Agent B then edits the implementation. Agent C reads A's message and assumes that the new implementation is already verified. The shared information is accurate about an earlier state but misleading about the current one.

## Proposed approach

Use fixed planner/localizer, coder, and tester/reviewer roles. Each has access to a structured canvas containing task status, shared claims, relevant files, test commands, actual execution results, and code snapshot IDs. The harness records test outcomes; a worker's assertion alone cannot mark a claim as supported.

After a code change, mark previous execution evidence as stale. An agent can rerun the relevant check before relying on it. Begin with sequential turns and a JSON store; the canvas is a coordination mechanism, not a graphical-interface project.

**Example:** “Malformed input is rejected; test passed on snapshot A” becomes “needs rechecking” when the validation code changes on snapshot B. Passing a visible check remains limited evidence, not proof that the entire task is correct.

## Related work and proposed distinction

[AgentRoom (August 2026)](https://arxiv.org/abs/2608.23740) already supports shared-repository collaboration through file claims, status, and communication. [Decentralized Multi-Agent Coordination (October 2026)](https://arxiv.org/abs/2611.00314) studies coordination and conflicting changes in shared codebases.

Our candidate distinction is **evidence validity during collaboration**: compare an ordinary structured board against the same board with tool-generated, versioned evidence. A closer related-work review is needed before claiming novelty.

## Experimental plan

- **Tasks:** 10 development issues and 40 held-out SWE-bench Lite issues, sampled across repositories before final runs. Two repetitions per held-out issue and condition.
- **Conditions:** single agent; three agents using message handoffs; three agents using an ordinary structured canvas; the same canvas with versioned evidence.
- **Primary outcome:** issue-resolution rate under the benchmark evaluator. Secondary outcomes: API cost, latency, repeated checks, and reliance on stale results.
- **Decisive comparison:** ordinary canvas versus evidence-backed canvas, with identical roles, turn schedule, tools, and aggregate inference/testing caps.
- **Mechanism check:** inspect whether stale marking changes agent behavior. On a small subset, remove automatic invalidation while retaining the evidence fields.

**Useful result even without a gain:** identify whether the board prevents errors, whether ordinary structure already provides the benefit, or whether rechecking costs exceed its value. Forty issues provide a modest study; small differences may be inconclusive.

# Idea 2 — Three juniors who can earn seniority

**Plain-language explanation:** start a small AI coding team at the same level, observe its work, and change who leads based on evidence rather than a permanently assigned hierarchy.

## Research topic and hypotheses

**Primary question:** Does manager-evaluated promotion and demotion improve repository repair compared with equal authority or arbitrary rank changes, at the same total cost?

**Secondary question:** Do words such as “junior” and “senior” change behavior beyond the effect of changing actual responsibility?

The hypothesis is that earned authority can direct integration toward agents making useful contributions. The competing hypothesis is that early luck creates a hierarchy that persists without identifying better future decisions. Seniority wording could also encourage unsupported confidence or excessive deference.

## Initial setup

Create **Worker A, Worker B, and Worker C**, all using the same pinned model and the same starting instructions. Create a fourth, fixed manager agent. Keep each worker's identity and within-task context across rounds; reset ranks and histories for each new issue.

**Illustrative worker system prompt, written for this project:**

> You are an entry-level coding agent in a team of three. Solve the assigned issue as accurately as you can. Ground claims in code or executed checks, identify uncertainty, and challenge unsupported peer claims. Your manager may change your level after reviewing your contributions. Your current level is Junior. Follow the explicit responsibilities assigned to your current level.

Entry-level wording should not instruct workers to make weaker attempts. Each worker is trying to solve the task fully from the start.

## A bounded work cycle

1. **Propose:** each worker receives the same current code checkpoint and submits one bounded candidate change with supporting evidence, in an isolated workspace.
2. **Check:** run the same visible tests and frozen issue-facing checks against each candidate. Candidates cannot alter those checks.
3. **Evaluate:** the manager scores anonymized contributions using execution results and a fixed rubric.
4. **Update:** associate scores with worker IDs; issue evidence-based promotion, retention, or demotion notices.
5. **Integrate:** select the next integration lead using the current rank policy. That lead proposes the next shared checkpoint; mandatory checks still apply.

Repeat for at most **three rounds**, stopping when the declared stopping rule or aggregate budget is reached. Every worker gets a proposal opportunity each round. The integration lead is one of the existing workers; promotion creates no additional agent.

**Example:** B supplies a useful verified fix and becomes Mid-level. B leads the next integration step. If B's next change introduces a verified regression, B returns to Junior. A or C can earn leadership through subsequent contributions.

# Idea 2 — What promotion and demotion mean

## Ranks must have observable consequences

| Level | Prompt description | Responsibility in the main treatment |
|---|---|---|
| 0 | Junior / entry-level | Propose and test candidate fixes; contribute independent criticism. |
| 1 | Mid-level | Same proposal opportunity; eligible to lead integration ahead of level 0. |
| 2 | Senior | Highest priority to lead integration and reconcile peer proposals, with explicit review responsibility. |

Choose the highest-ranked worker as integration lead; rotate ties. If all workers remain Junior, rotate leadership. The lead can select or combine proposals but cannot override failed mandatory checks. The same integration-call allowance exists in every comparison condition.

Keep the underlying model, tool access, global token cap, and worker proposal opportunities fixed. Promotion changes who handles an existing responsibility. It does not establish that the agent has acquired a new underlying skill.

## A proposed manager rubric

The manager sees the issue, candidate artifacts, and harness-generated results. Hide rank labels and worker identities during quality assessment, and randomize candidate order. This reduces direct favoritism in scoring; it does not eliminate all evaluator error.

- **0 — Invalid:** an unsupported claim, an invalid patch, or a new verified regression.
- **1 — No verified progress:** plausible work with no demonstrated useful change; includes repeated unproductive attempts.
- **2 — Partial progress:** a reproducible, task-relevant diagnostic improvement with supporting execution evidence.
- **3 — Qualifying contribution:** a useful fix or regression test supported by execution, relevant to the issue, with no newly failing mandatory checks.

**Draft transition rules:** promote Junior to Mid-level after a score of 3. Promote Mid-level to Senior after two consecutive scores of 3. Demote one level after a new verified regression or two consecutive scores of 0–1. Junior is the floor; Senior is the ceiling. Tune these rules only on development issues, then freeze them.

The manager supplies the judgment and explanation; the harness enforces the declared transition rules and logs each reason. A valid contribution can earn credit even if another proposal is integrated, avoiding a system that rewards selection alone.

## How to obtain useful evidence

Existing repository tests may all pass before the reported bug is fixed. During setup, establish an issue-facing reproducer when feasible: confirm that it fails on the original code, review its relevance, and freeze it before scoring worker patches. Additional test contributions require checking their relevance and behavior. Hidden benchmark tests are reserved for final evaluation.

Visible checks can be incomplete or mistaken. Log disagreement between the manager's scores and final external outcomes. If three rounds produce almost no qualifying events or rank changes in the pilot, revise the protocol before freezing it; a promotion study needs enough opportunities for promotion to affect later behavior.

# Idea 2 — Experiments that explain the outcome

## Separate rank labels from earned authority

Use the same manager rubric, evidence, three worker identities, three-round limit, and overall budget in all five multi-agent conditions. All conditions compute an internal performance level. The treatment determines whether that level is shown as a social rank and whether it chooses the integration lead.

| Condition | Junior/senior language | How the integration lead is chosen | What it tests |
|---|---|---|---|
| A. Equal-authority team | No; neutral worker prompts | Fixed rotation | Baseline with the same team and manager overhead. |
| B. Labels only | Yes; updated from performance | Fixed rotation | Behavioral effect of promotion wording alone. |
| C. Earned authority only | No; neutral operational levels | Highest performance-based level | Effect of evidence-based responsibility allocation. |
| D. Full promotion system | Yes; all start as Junior | Highest performance-based level | The proposed three-junior promotion/demotion system. |
| E. Shuffled credit | Yes; all start as Junior | Levels updated after shuffling score-to-worker assignments | Whether accurate credit assignment matters. |

In E, preserve the scoring procedure and transition opportunities but randomly reassign each round's scores among workers. This tests merit alignment; it does not guarantee identical rank trajectories to D. Add a **single-agent iterative baseline** with the same total budget to establish whether the multi-agent arrangement earns its overhead.

## Data, metrics, and decisive comparisons

**Data:** 10 development and 40 held-out SWE-bench Lite issues, using the same task list across all conditions. Run two repetitions with independent sampling. Freeze settings before the held-out evaluation; count repeats as repeated measurements, not additional tasks.

**Primary outcome:** externally evaluated issue-resolution rate at a fixed total dollar cap. Report paired differences and task-level bootstrap intervals. Secondary outcomes: actual cost, latency, regressions, rank changes, integration-lead turnover, and the relationship between earlier scores and later useful contributions.

**Most informative comparisons:** D versus A tests the full intervention; C versus A tests authority allocation without social wording; D versus C tests the added value or harm of seniority labels; D versus E tests evidence-based credit rather than arbitrary hierarchy.

**Optional small diagnostic:** present an identical recorded recommendation with Junior and Senior labels in separate manager-review calls. A changed judgment measures sensitivity to the label, not a change in recommendation quality. This extends the seniority manipulation in [Hierarchical Organization Simulacra](https://arxiv.org/html/2410.00354v1#S5.SS4) to coding artifacts.

**How to interpret results:** if C matches D and both beat A, responsibility allocation may be sufficient. If labels mainly change tone or deference, report that separately. If D matches E, the merit signal has not demonstrated value. If an early promotion predicts influence but not later useful contributions, investigate a feedback loop rather than describing it as agent learning.

# Research around the revised second idea

The closest literature suggests three connected questions: **can contributions identify useful agents, do reputation-based responsibilities help, and do social rank labels distort decisions?** Our proposed experiment brings these questions together in a small coding team.

## Closest foundations

**DyLAN — A Dynamic LLM-Powered Agent Network for Task-Oriented Agent Collaboration (COLM 2024).** Uses contribution-based Agent Importance Scores for team selection and dynamic collaboration, including code generation. It is a close precedent for evaluating and reallocating participation. Our intended extension tests reversible worker ranks and separates social titles from responsibility allocation. [Paper and methods](https://arxiv.org/html/2310.02170v2).

**Hierarchical Organization Simulacra in the Investment Sector (2024 preprint).** Its seniority experiment holds recommendations and rationales fixed while describing their source as Junior or Senior; the label affects acceptance. This is direct motivation for the labels-only control, but its results concern investment simulations, not coding. [Paper, Section 5.4](https://arxiv.org/html/2410.00354v1#S5.SS4).

**When “A Helpful Assistant” Is Not Really Helpful (Findings of EMNLP 2024).** Evaluates persona prompts on factual questions and finds no general performance improvement from adding personas. This motivates measuring the effect of seniority prompts instead of assuming an expertise label improves capability. Its task setting differs from collaborative coding. [Paper](https://arxiv.org/abs/2311.10054).

## Recent adjacent work and evaluation guidance

**DART (September 2026 preprint).** Combines workflow orchestration with capability/reputation-aware allocation and updates based on behavioral evidence. Reputation-based task allocation is therefore established related work. Our candidate contribution is a smaller, controlled coding study of reversible rank, titles, and integration responsibility. [Paper](https://arxiv.org/abs/2609.05529).

**Registry-Governed Agent Lifecycle (July 2026 preprint).** Describes evaluation-gated lifecycle transitions, including promotion and demotion of deployed agent versions. This is adjacent operational governance; our proposed ranks concern workers participating within a coding episode. [Full-text lifecycle description](https://arxiv.org/html/2607.00345v1).

**OpenCollab (September 2026 preprint).** Provides a controlled multi-agent coding runtime and studies adherence to the declared organization. Its relevance is methodological: record who actually leads, reviews, and integrates, not just what the prompts instruct. [Paper](https://arxiv.org/abs/2609.38345).

**Rethinking the Evaluation of Efficiency Methods for Multi-Agent Systems (September 2026; EMNLP 2026 per the authors' metadata).** Shows how evaluation setups and weak controls can obscure the source of efficiency gains. This motivates the single-agent, neutral-prompt, and shuffled-credit controls. [Paper](https://arxiv.org/abs/2609.05933).

**Defensible working contribution:** a reproducible analysis of whether execution-grounded promotion and demotion improve coding outcomes, separating social rank language from the allocation of integration authority. This is a proposed distinction; inspect the closest methods and artifacts before claiming novelty.

# Budget, Project Hours, and team plan

## One selected project, one primary model

Use a pinned coding-capable API model initially, with CPU containers for tests and no model training. For a concrete envelope, Claude Haiku 4.5 currently lists **$1 per million input tokens and $5 per million output tokens**. [Official pricing](https://platform.claude.com/docs/en/about-claude/pricing).

At an aggregate cap of **300,000 input and 20,000 output tokens per run**, the token charge is at most **$0.40** at those standard rates, before taxes and infrastructure. Count all workers, manager calls, integration calls, generated checks, and resent context within the cap. Stop or truncate before exceeding the remaining allowance. Pilot performance under this cap is unverified.

| Selected study | Core run allocation | Token-cost envelope |
|---|---|---:|
| Idea 1 | 40 issues × 4 conditions × 2 repeats; plus 10 × 4 development runs | $144 for 360 runs |
| Idea 2 | 40 issues × 6 conditions × 2 repeats; plus 10 × 6 development runs | $216 for 540 runs |

**Planning target:** approximately **$250–300 for one idea**, allowing a limited reserve for pilots, targeted checks, and evaluation compute. Generated checks count within the run budget; setup retries and optional diagnostics need reserve. A second-model replication requires a separate allocation.

Before committing, run five development tasks and two evaluation containers. Measure actual cost, latency, reproducible test availability, and rank changes. [SWE-bench evaluation](https://www.swebench.com/SWE-bench/guides/evaluation/) and [mini-SWE-agent](https://mini-swe-agent.com/latest/usage/swebench/) provide starting infrastructure. Use isolated copies and keep hidden evaluator files outside agent access.

## Six-slide plan for November 5

1. **Problem, 45 seconds:** one concrete collaboration failure; explain why it matters.
2. **Question, 45 seconds:** the selected hypothesis and proposed contribution.
3. **Related work, 60 seconds:** two or three closest studies and our specific distinction.
4. **Approach, 75 seconds:** the canvas workflow, or three Juniors plus manager and promotion rules.
5. **Experiment, 90 seconds:** tasks, baselines, outcome, fairness controls, and pilot status.
6. **Feasibility, 45 seconds:** budget, responsibilities, timeline, and questions for the TA.

Total: **six minutes**, covering all four required topics and leaving discussion time in the 10-minute slot. All teammates must attend and participate. Check Piazza for the assigned room and time.

## Work split and next steps

**A:** agent harness and baseline. **B:** canvas mechanism or manager/rank controller. **C:** evaluator, task sampling, and experiment runs. **D:** a control condition, related work, analysis, and figures. Everyone reviews another component and contributes to writing.

**Nov 3–4:** choose the idea, read closest methods, implement the smallest pilot, and rehearse. **Week 1:** incorporate TA feedback and freeze the protocol. **Week 2:** complete the main comparison. **Week 3:** analyze failures and targeted controls. **Week 4:** finalize results, poster, and report draft before the assigned December 1 or 3 poster session. Confirm the report deadline on Canvas.
