# When Should an Agent Trust Its Memory?  
Versioning, Retention, Lifetime Prediction, and Reader Freshness

*Integrated team reading copy generated from the ACL LaTeX source. `main.tex` is authoritative. Author review and a compiled-PDF layout/page-count check remain before submission.*

## Abstract

Long-term memory can fail because the wrong version is selected, a
useful plan is evicted, an unannounced change is missed, or a reader
trusts stale evidence. We study these four decisions through a shared
fact-memory architecture and complementary evaluations, with matched
controls within each study. On 100 controlled-update questions sharing
one context, selective version retrieval scores 45%, versus 15% for
append-only facts and 44% for overwriting; on 50 conversational
histories it scores 32%, below overwriting at 38%. Under storage
pressure, protecting upcoming plans adds 3–4 percentage points in
full-timeline success, with intervals including zero. Predicted
lifetimes improve masked-update Memora results, but the added benefit of
version chains depends on the reader, and hard expiry harms
stated-update accuracy on transfer. When the needed memory is shown in
synthetic tool-choice probes, a freshness hint reduces stale calls from
34.1% to 4.5%, whereas a time label alone raises them to 59.5%.
Extraction and retrieval fixes improve trip decisions while damaging
historical recall and cancellation handling. Together, these studies
show why memory correctness requires separate tests of retention,
applicability, evidence exposure and reader behavior; gains at one stage
do not establish a reliable combined system.

# Introduction

A memory that correctly retains an old address can still cause an agent
to search the wrong city. Deleting it may avoid that action while making
a historical question unanswerable. A future trip can disappear under
storage pressure before it becomes relevant. Even when the right
information is stored, retrieval may omit it or a reader may trust an
old statement beyond what its evidence supports. These failures involve
different decisions.

We investigate four questions: which observed version applies; which
facts should survive a storage cap; whether a lifetime predicted at
write time helps detect silent endings; and how the reader should use
uncertain freshness. Our common representation separates source-grounded
facts, observation dates, supported validity windows and the view shown
to a reader. The studies share interfaces and selected combinations,
while using different models, datasets and scoring protocols. We compare
methods within each study and do not pool their scores into a common
leaderboard.

Our contribution is a focused empirical decomposition with reproducible
versioning artifacts and documented branch protocols. The results
include scoped improvements and failures. Version selection helps one
controlled update context but does not beat an overwrite snapshot
reliably across benchmarks. Retaining upcoming plans yields small
uncertain gains. Lifetimes and reader hints can reduce stale behavior,
but hard predicted expiry, authoritative labels and retrieval fixes can
introduce other harms. We analyze these interactions rather than
claiming that combining favorable rows from separate experiments
produces a better agent.

# Related Work

#### Structured and evolving memory.

MemGPT manages memory across tiers beyond a model’s immediate context
(Packer et al. 2023). A-MEM maintains structured, linked memory notes
(Xu et al. 2025), while Zep models temporal relationships (Rasmussen et
al. 2025). FlexA-Mem distinguishes archived information from the memory
rendered under a budget (Xu et al. 2026). Our archive/view split and
retention policies build on these general concerns. We do not claim that
version storage, temporal metadata, or selective rendering is
individually novel.

#### Duration and freshness.

ScrubJay-MEM studies content-dependent perishability and episodic memory
(Bhandari et al. 2026). UDS-Time supplies human event-duration
annotations (Vashishtha, Van Durme, and White 2019); event duration,
however, need not equal how long a personal assertion remains true. We
test that transfer explicitly through word priors, record-type lifetimes
and reader-facing freshness cues. A clarification tool is evaluated as
an offline action choice, not as an implemented conversation with a real
user.

#### Evaluation.

LongMemEval tests memory over dated conversations, including updates and
temporal questions (Wu et al. 2025). MemoryAgentBench includes
incremental memory competencies (Hu, Wang, and McAuley 2025). Memora
emphasizes evolving personal histories and obsolete information (Uddin
et al. 2026). We use selected benchmark data and derived tests, not all
upstream evaluation pipelines. In particular, our masked Memora pairs
use balanced accuracy rather than the release’s FAMA score. Published
aggregate scores are not matched baselines for our subsets.

# Data

#### Versioning benchmarks.

From MemoryAgentBench’s FactConsolidation single-/multi-hop 6k sources
we select ten development and 100 test questions, balanced by category.
The two source labels share one exact history. Test questions and
normalized texts exclude development questions, but the context is
shared. This is a question holdout with one independent context. From
cleaned LongMemEval-S we select six development and 50 test histories
with distinct development/test histories and question texts. Test counts
are nine knowledge-update, nine multi-session, and eight each of user,
assistant, preference and temporal questions. No selected item is
abstention-labeled. Seeds are 42/43 for development/test. Complete
histories are retained; gold evidence annotations do not enter
ingestion. Frozen revisions and selections are packaged.

#### Masked endings and transfer.

The lifetime study derives masked-update/control pairs from Memora’s ten
personas and weekly/monthly/quarterly timelines. For a replaced memory,
sessions from its replacement date onward are hidden, except its
original add session. A never-replaced control is matched within 50% of
the elapsed gap. Five personas supply development (1,687 pairs), five
test (1,700), split with seed 1768. These are project-derived labels,
not native Memora questions. UDS-Time training duration labels supply
the word prior; its scripted stream evaluation is development-only.

The reader study constructs 44 reviewed facts from 72 answerable
LongMemEval knowledge-update questions: 12 development and 32 test. Each
has a stated arm, a hidden-update arm, and a still-true arm dated one
minute before the first removed update. The lifetime study uses the same
facts and split with its own extractor/judge. Thus their rates are
separate experiments, not additional independent samples. Hidden labels
encode the construction’s expected behavior; the absence of a message
alone does not logically prove that a real-world fact ended.

#### Trips and open-ended stays.

The retention study generates 20 development and 100 test timelines from
ten families: advance notice, late pressure, short trips, cancellations,
extensions, changed cities, overlaps, undated plans, returning home and
durable-fact competition. Each timeline has three tool-choice probes
(before/during/after), one historical and one durable recall probe.

Reader phase 3 generates 100 development and 1,280 test stay stories,
including follow-ups, with probes up to 90 days later. Only prespecified
clear cases are scored: for example, a days-long visit is assumed over
by day 21, while a recent move persists. Medium cases are descriptive.
Phase 4 uses 20 development and 300 fresh timelines from the trip
generator. New split pools and frozen protocols reduce direct overlap,
but test wording and scenario families remain synthetic and closely
related.

# Method

## Shared records and version selection

A fact stores entity, attribute, value, scope, operation, source,
verbatim quote, ordinal, observation timestamp and optional validity
interval. The canonical key is
``` math
k(f)=(\operatorname{entity}(f),\operatorname{attribute}(f),\operatorname{scope}(f)).
```
Conservative normalization joins mechanical variants and a fixed alias
map, not arbitrary semantic equivalents. Observation cutoffs prevent
future messages from entering a read. Effective time defaults to
observation time and then ordinal. `set` replaces exclusive state, `add`
retains coexisting events, and `retract` removes a specified value. The
resolver chooses latest state before checking its exclusive end date,
preventing overwritten values from reviving after expiry.

<div id="tab:policies">

| Policy | View supplied to the reader |
|:---|:---|
| C0 | Relevance-only facts; no supersession labels or filtering. |
| C1 | Current snapshot; discarded versions excluded from ranking and reads. |
| C2 | Archived keys; applicable state, or historical records for history reads. |
| C3 | Same archived candidates as C2; version chains with statuses. |
| Raw RAG | BM25 source passages with no LLM fact extraction. |

Evaluated memory policies; extraction is shared by C0–C3.

</div>

C0–C3 share extraction in the versioning study
(Table <a href="#tab:policies" data-reference-type="ref"
data-reference="tab:policies">1</a>). BM25 ($`k_1=1.2,b=0.75`$) selects
up to eight keys or source passages. A rule planner chooses current,
history or explicit ISO-date point-in-time reads. Complete blocks are
packed within 2,048 estimated tokens (UTF-8 bytes divided by four,
rounded upward). C1 ranks a snapshot while C2/C3 rank archived keys;
C0/C2 also differ in ordering and labels. Comparisons therefore evaluate
complete policies, not pure causal effects of archive retention.

Extraction sees sources but no questions/answers. It validates JSON,
dates and verbatim quotations; a quotation establishes provenance, not
full semantic entailment. Versioning chunks target 6,000 characters,
with bounded repair/splitting. Exhausted leaves become explicitly
unresolved source passages. The store is consequently hybrid. The reader
receives one injected view and answers once; this study is a memory
component evaluation, not an interactive tool-agent rollout.

## Retention under a byte cap

On overflow, retention ranks whole version chains, retaining those that
fit the serialized UTF-8 byte allowance. Chain-level eviction avoids
reviving an old value by dropping only its correction. Recency
prioritizes newer chains. Active-only first protects events whose
extracted start/end window covers the current time. Upcoming-plus-active
next protects future dated events, then falls back to recency. Only
explicitly bounded extracted events receive protection; a future event
is retained without becoming applicable early. Caps are 900/2,400 bytes,
including quotes. All policies retain C2 reads and the same reader
allowance. Full-archive C2 is a control.

## Predicted lifetime

For a statement stored at $`t_o`$, the lifetime predictor supplies
$`\hat L`$ and an end estimate $`\hat t_e=t_o+\hat L`$. A UDS-Time
head-verb prior uses training duration buckets and a log shift of 3.75
fitted on Memora dev. A per-kind predictor assigns development median
lifetimes to seven Memora record types, with the type read from text.
To-do/preference lifetimes are zero days; document/calendar/goal
lifetimes are 1.5/4.5/6.5 days; expense/steps never end. A single tuned
age cutoff and a rule using native Memora category fields are essential
controls. Fitting holds out each dev persona, then freezes the final
predictor before test.

Hard expiry writes `valid_to`; soft expiry appends a predicted date to
the text without changing applicability. C0 plus expiry is
lifetime-only; C3 plus expiry adds version chains/statuses. True end
dates are diagnostic references using withheld information, not
deployable predictors. Additional TF-IDF/logistic models test whether
text gains exceed category shortcuts.

## Reader cues and pipeline interventions

The tool-choice reader chooses `search_restaurants(city)` or
`clarify_location()`; the harness scores the call without executing a
restaurant search. A time label describes stated windows or says no end
date was stated. A separate hint asks the reader to consider whether an
undated situation still holds and to clarify if it likely does not.
Label, hint, reliability wording and tool cue receive ablations.

Phase 4 E1 adds an extraction instruction to bind a trip’s place and
dates in one record. R1 pins up to four keys with windows covering the
question date and resolves equal scores newest-first. R2 substitutes
terms from an LLM planner. K32 shows up to 32 keys, controlling for
wider exposure. The original extractor/retriever are E0/R0. R1 uses the
question date even for historical questions, an important limitation.

## Models, scoring and uncertainty

Versioning uses Sail , temperature zero, reasoning off, 2,048
extractor/1,024 reader output tokens. FactConsolidation correctness is
normalized reference-substring matching on the complete answer; it is
not every upstream parsing step. LongMemEval uses the upstream rubric
with Fireworks , low reasoning, 4,096 output tokens.

Retention uses Fireworks . Reader tool studies use Sail , default
reasoning, 256 output tokens with one 4,096-token retry for cutoffs.
Lifetime Memora uses DeepSeek with reasoning off/256 output tokens and a
second GLM reader with default reasoning/1,024 output tokens. The latter
therefore tests a reader configuration, not only model identity. Most
conditions have one replicate; selected reader subsets have three. No
branch trains an LLM.

Full-timeline success requires all three actions correct. Recall uses
normalized exact match. Stale-call and false-doubt rates retain their
study-specific annotated denominators. Memora balanced accuracy averages
correct ended/holds decisions over matched pairs; unparsed replies count
wrong. Hidden-fact pair score averages non-stale and non-false-doubt
rates.

Paired bootstrap intervals use 2,000 resamples at the context, timeline,
story or fact unit. Memora reports five-persona cluster intervals and
pair-level intervals, whose uncertainty differs. Reader tests use exact
McNemar with prespecified Holm families; phase 3 tests day 21 while its
reported rate differences span scored days. A nonsignificant harm test
is not evidence of safety. Execution and billing accounting are
separate.

# Results

## Version selection and cost

<div id="tab:accuracy">

|         |             |             |
|:--------|------------:|------------:|
| Policy  | FactConsol. | LongMemEval |
|         |   $`n=100`$ |    $`n=50`$ |
| Raw RAG |          25 |          32 |
| C0      |          15 |          34 |
| C1      |          44 |      **38** |
| **C2**  |      **45** |          32 |
| C3      |          41 |          32 |

Held-out accuracy (%). FactConsolidation uses substring matching;
LongMemEval uses model judging. Bold identifies each dataset’s highest
observed score. All 750 answer records were scored.

</div>

All 750 versioning-study answers are scored. C2 gains 30 points over C0
on FactConsolidation, but only one question over C1. Single-hop accuracy
is 39/50 for both; multi-hop is 6/50 versus 5/50. With only one shared
context, no context-bootstrap interval is estimable.

On LongMemEval, C2 scores 16/50 versus C1’s 19/50 and C0’s 17/50. C2–C0
is $`-2`$ points \[95% CI $`-8,+4`$\]; C2–C1 is $`-6`$ \[$`-14,0`$\].
C2/C3 contexts are identical for 30/50 questions, answers for 48/50, and
correctness for all 50. The planner chooses 41 current/nine history
reads and zero explicit `as_of` reads; FactConsolidation chooses 100
current reads. These runs do not establish point-in-time archive gains.
All policies fail the eight temporal-reasoning questions.

C2 reader input falls 51.5% versus Raw RAG on FactConsolidation and
22.7% on LongMemEval. Including shared ingestion, logical totals are
1,599 versus 2,023 tokens/question on the former, but 778,051 versus
2,034 on the latter’s one-question-per-history workload. Extraction
overhead reverses reader-only savings. Full token/timing tables are in
the appendix.

## Retention: small gains and recall trade-offs

<div id="tab:retention">

| Cap (B) | Active | Upc.+active | $`\Delta`$ \[95% CI\] |
|--------:|-------:|------------:|----------------------:|
|     900 |     45 |          48 |         +3 \[-3, +9\] |
|    2400 |     39 |          43 |         +4 \[+0, +9\] |

Full-timeline success (%) on 100 trip timelines, active-only versus
upcoming-plus-active retention. Differences are paired percentage
points; both intervals include zero.

</div>

Upcoming-plus-active retention beats active-only by 3/4 points at
900/2,400 bytes; both paired intervals include zero
(Table <a href="#tab:retention" data-reference-type="ref"
data-reference="tab:retention">3</a>). During-trip accuracy rises from
50% to 54% at both caps, and historical recall from 14% to 22% and 17%
to 23%. Durable recall ties within each cap (42%/89%). Stale calls tie
at 4/120 at 900 bytes and rise from 11 to 12/120 at 2,400 bytes. More
capacity preserves durable facts but also retains misleading plans:
upcoming-plus-active full-timeline success is 48% at 900 bytes and 43%
at 2,400 bytes. The development advantage was 25 points, so development
figures would substantially overstate held-out evidence.

## Lifetimes: reader-dependent gains and transfer harm

<div id="tab:lifetime">

| Condition                   | DeepSeek |  GLM |
|:----------------------------|---------:|-----:|
| C0                          |     56.4 | 47.5 |
| C3                          |     53.6 | 47.1 |
| C0 + kind lifetime          |     75.4 | 91.1 |
| C3 + kind lifetime          |     88.0 | 90.6 |
| C0 + word lifetime          |     69.1 | 69.6 |
| C3 + word lifetime          |     69.1 | 68.8 |
| Category cutoff (no reader) |     93.6 | 93.6 |

Memora masked-pair test balanced accuracy (%), $`n=1{,}700`$ pairs.
Lifetimes are frozen from development. Reader settings differ; these are
not the versioning benchmark subsets.

</div>

On 1,700 Memora test pairs, a per-kind end date improves C0 with both
readers (Table <a href="#tab:lifetime" data-reference-type="ref"
data-reference="tab:lifetime">4</a>). Adding version chains to it gains
12.6 points \[$`+11.2,+14.0`$\] with DeepSeek, but $`-0.5`$
\[$`-1.0,-0.0`$, rounded\] with GLM. Word-prior lifetimes show no
positive added chain benefit. These are pair-level intervals; only five
test personas support independent-persona generalization. Every reader
row remains below the native-category rule at 93.6%. GLM has 412/20,400
unparsed/missing replies, counted wrong.

Age-plus-text logistic models reach 97.3–97.5% on Memora. On an
exploratory subset without list-subcategory controls, they score
97.1–97.3% versus the category rule’s 97.4%. The shortcut analysis
weakens a claim that text learned general fact lifetimes.

On the 32 hidden-update test facts, no predictor demonstrates
improvement over one age cutoff tuned on 12 dev facts: 65.6% balanced
accuracy versus 62.5% for the word prior and 54.7% per-kind. With the
reader, hard per-kind expiry cuts stale answers from 65.6% to 9.4%, but
raises false doubt from 34.4% to 84.4% and lowers stated-update accuracy
from 59.4% to 12.5%. Its pair score is 53.1%, versus 50% for C3. Soft
expiry preserves more stated accuracy but leaves 59.4% stale answers.
This is a trade-off, not a general improvement in correctness.

## Reader freshness and upstream exposure

Phase 1’s optional doubt/confirmation text tags are unused in all 648
confirmation replies. Its 32-fact stale-answer rate rises from 15/32 to
23/32 while ordinary 120-question LongMemEval accuracy rises from 58/120
to 68/120. The reply-format change reduces abstention, confounding a
claim that confirmation itself worked.

In phase 3, the stay is shown by design. Label-plus-hint reduces stale
tool calls from 437/1,280 (34.1%) to 58/1,280 (4.5%): $`-29.6`$ points
\[$`-33.2,-26.1`$\], with day-21 Holm $`p<.001`$. Unnecessary
clarification changes from 9/1,120 to 16/1,120: $`+0.6`$ points
\[$`-0.7,+1.8`$\], Holm $`p=.727`$. A time label alone raises stale
calls to 762/1,280 (59.5%). The hint alone gives 29/1,280 (2.3%);
removing the explicit clarification tool cue gives 225/1,280 (17.6%).
The effect depends on the instruction, action vocabulary and assumed
labels, not simply adding temporal metadata.

<figure id="fig:freshness">
<img src="figures/freshness_tradeoffs.png" alt="freshness tradeoffs" />
<figcaption>Reader phase 3: stale calls and unnecessary clarification
have different denominators and axis scales. The needed stay is always
shown. Bars are descriptive rates; paired inference appears in the
text.</figcaption>
</figure>

<div id="tab:pipeline">

| Config.  | Timeline | History | Stale /360 |
|:---------|---------:|--------:|-----------:|
| R0 + E0  |     39.7 |    59.7 |         26 |
| R1 + E0  |     46.0 |    52.3 |         34 |
| R0 + E1  |     41.0 |    32.3 |         10 |
| R1 + E1  |     75.3 |    24.0 |         34 |
| K32 + E0 |     80.7 |    98.0 |         25 |

Pipeline phase 4: full-timeline success and historical recall (%) on 300
new trip timelines, full archive. Extraction/retrieval gains come with
historical and cancellation harms.

</div>

On the retention test, phase 2 attributes 108/117 errors to evidence
missing before reading. In phase 4’s fresh 300 timelines, E1+R1 raises
full-timeline success from 119/300 to 226/300: $`+35.7`$ points
\[$`+26.3,+43.7`$\], Holm $`p<.001`$
(Table <a href="#tab:pipeline" data-reference-type="ref"
data-reference="tab:pipeline">5</a>). But historical recall falls from
179/300 to 72/300, and cancelled/uncertain during-trip success falls
from 53/60 to 2/60. The overall stale-call harm test misses this
subgroup failure. K32 reaches 242/300 full-timeline and 294/300
historical success, showing how much short synthetic stories benefit
from wider exposure; it was not formally compared with E1+R1.

# Discussion

#### Applicability is not confidence.

Observed supersession, retention priority and predicted expiry answer
different questions. A future plan can be worth keeping without being
current. A fact lacking an update can be known to have been stated
without being known to remain true. Treating an uncertain end estimate
as an observed bound can suppress an explicit update, while calling a
time label reliable can strengthen misplaced trust. A useful combined
design should preserve the provenance and uncertainty of these signals.

#### Evidence exposure mediates apparent gains.

The versioning study’s equivalent C2/C3 contexts and the reader study’s
retrieval diagnosis show that a stored capability is not necessarily
exercised. E1 makes coherent dated records more common; R1 makes them
visible, but a cancellation under another key can leave an obsolete plan
looking current. R1’s question-date pinning also fails to preserve the
proper target for some historical reads. Showing more records helps the
short trip stories, but is not a demonstrated solution for long
histories or tight token budgets.

#### Combination evidence has boundaries.

Lifetime-plus-C3 is already tested on Memora; retention-plus-pipeline
changes are tested on fresh trips. No reported run combines all four
branches on one matched test, and no lifetime row exists on the
versioning study’s 100/50 subsets. Their separate gains cannot be added.
Next steps are a frozen lifetime overlay with harm checks on the dated
versioning subset, and a matched factorial trip study covering
retention, lifetime and reader cue under fixed versioning. Undated
FactConsolidation should be an invariance control rather than receiving
invented calendar dates.

#### Efficiency depends on the workload.

Ingestion is physically shared but logically charged to every fact
policy. The observed token means imply hypothetical crossovers near 60
repeated queries per FactConsolidation stream and 1,681 per LongMemEval
history, assuming no new ingestion and unchanged reader costs. They are
not measured workloads or dollar thresholds. Synthetic short-story tool
studies and long-history extraction have different costs; their branch
ledgers must remain separate.

# Conclusion and Future Work

Memory management requires retaining useful evidence, selecting the
right version, representing uncertain validity and guiding its use. Our
matched studies show benefits in particular settings, alongside weak
retention effects, reader-dependent lifetime gains, transfer abstention
and severe historical/cancellation harms. No component establishes a
universally better memory system. Future experiments should preserve
observed versus predicted validity, improve semantic key consistency,
align retrieval with the time asked about, and test combined policies
with explicit harm checks.

# Limitations

The four studies are complementary, not one controlled benchmark suite.
Models, hosts, prompts, caps, extractors and judges differ across
branches; we have no matched all-component system result. The versioning
corpus has one controlled context and 50 conversational histories.
Memora has only five test personas, strong category/template cues and
reused controls; pair-level intervals do not establish
independent-persona certainty. Later frozen methods revisit its test
set, so per-row intervals do not account for all model choices. Lifetime
transfer tunes on just 12 facts.

The trip/stay tests are synthetic with assumed labels, overlapping
scenario families and mostly one replicate. Retention scenario IDs are
visible, whereas newer reader stories use opaque IDs. Reader phase 3
supplies the needed stay by design; phase 4 fixes target earlier errors
and fail harm checks. Cancellation, overlap and historical subgroups
expose failures hidden by aggregate stale-call rates. Cutoff replies
count wrong but not stale or unnecessary clarification, potentially
favoring failed replies.

Extraction quotes do not prove entailment; normalization is not semantic
identity resolution. Fallback passages create hybrid stores, ordinal
order can follow model output, and explicit `as_of` mode was not invoked
in the versioning tests. Substring scores can reward contradictions;
model judges have no agreement study. Only versioning raw artifacts are
locally audited here; the other quantitative results are integrated from
checksummed author handoffs, with raw files held on their branches or
working folders. No cold-cache latency or verified team-wide dollar
invoice is available. No interactive user deployment or general safety
claim follows.

# Ethical Considerations

Stale personal memory can misdirect actions, while premature expiry can
erase usable evidence or burden a user with clarification. Preserving an
archive also preserves sensitive historical information. Provenance and
abstention instructions are useful controls, but do not establish safe
retention or deletion behavior in deployment. Predictions about expiry
should remain distinguishable from user-stated dates and corrections.

The studies use released or generated data and offline probes.
Restaurant search calls are scored without being executed, and no real
user receives a clarification. Local caches contain plaintext benchmark
histories and responses. Shared artifacts exclude API keys, private
credit codes and request caches; teammates use their own course
accounts. Access and redistribution should follow source and provider
terms. AI tools assisted implementation, debugging, synthesis and
writing; the authors remain responsible for reviewing claims and
understanding submitted work.

Templated personas and assumed stay durations represent a narrow range
of lives. A lifetime prior could generalize occupational or cultural
expectations unfairly and ask some users for confirmation more often.
Archives could also support unwanted tracking of obsolete personal
details. Our tests neither measure these biases nor justify deployment
without appropriate consent, access controls and deletion mechanisms.

# Team Member Contributions

Shantanu Shastri developed and evaluated the versioned-memory branch,
assembled its reproducibility artifacts, and integrated the team report.
Prithiraj Bhuyan designed and evaluated chain-level retention under
storage caps and the trip-timeline generator. Mingxi Yan developed
lifetime predictors, masked-update evaluation, transfer analyses and the
two-reader Memora comparisons. Sanath Mahesh studied reader freshness
cues, clarification behavior, error attribution and extraction/retrieval
fixes. Each member supplied the methods, results and limitations for
their branch. The integration follows these handoffs; all authors should
review the complete report and contribution statement before submission.

<span id="page:mainend" label="page:mainend"></span>

# Study Registry and Evidence Provenance

The four studies share memory interfaces but have different evaluation
identities. Their scores must not be averaged or treated as
replications.

1.  Version selection: Sail DeepSeek extraction/reading, 100
    FactConsolidation questions and 50 LongMemEval histories; substring
    and Fireworks GLM-5.3 model judging respectively. Raw predictions,
    frozen selections, stores and physical ledgers are locally audited.

2.  Retention: Fireworks GLM-5.3-Flash, 100 synthetic trip timelines,
    seven configurations and 3,500 scored evaluations; branch , run
    commit .

3.  Lifetime: 1,700 masked Memora test pairs, two reader configurations,
    plus transfer on 32 held-out facts. Code and source results remain
    in Mingxi’s working folder. The checksummed handoff records the
    protocols, counts, result files and limitations; it does not provide
    a code release.

4.  Reader freshness: branch , commit ; phase 1 uses DeepSeek with a
    Kimi judge, phases 2–4 GLM-5.3-Flash on Sail with exact tool/text
    scoring. Reported frozen protocols and recounts come from the
    author’s handoff, not a new local execution.

The three supplied reports are preserved under with SHA-256 checksums in
. Their transcription is . Tables/figures regenerated from that
transcription remain author-reported evidence, not an independent audit.
Quoted differences can differ by 0.1 from subtracting displayed rounded
percentages. The original versioning-only draft is archived separately.

#### Additional settings and hygiene.

Lifetime word-prior verbs absent from UDS-Time use a training-median
bucket; 25/44 transfer verbs were in the table. The global transfer
cutoff is 14.2 days, tuned on 12 facts. Logistic models use
L2-regularized age/TF-IDF features with digits dropped and dev-only
regularization selection. GLM’s larger cap and default reasoning
confound attributing cross-reader differences solely to model weights.
E13 intervals are pair-level; E12 also reports persona-cluster
intervals. The stronger independence unit is coarse with five personas,
and repeated/matched controls can create more dependence than pair-level
intervals represent.

Reader phase 1 uses with the upstream LongMemEval prompt; its baseline
differs from the versioning baseline in sample, output cap and judge.
Its 120-question subset includes eight abstention cases. New reader
scenarios use opaque IDs; retention’s original scenario-bearing IDs were
retained in replay. Phase 4 fixes were motivated by earlier errors and
evaluated on new stories from the same families. Replicate subsets are
seeded quarters, not independent fresh datasets.

# Additional Team Results

<div class="table*">

| Cap (B) | Policy            | Timeline | During | History | Durable | Stale /120 |
|:--------|:------------------|---------:|-------:|--------:|--------:|-----------:|
| Full    | C2                |       38 |     49 |      69 |     100 |         16 |
| 900     | Recency           |       45 |     49 |      11 |      43 |          4 |
| 900     | Active            |       45 |     50 |      14 |      42 |          4 |
| 900     | Upcoming + active |       48 |     54 |      22 |      42 |          4 |
| 2400    | Recency           |       38 |     48 |      15 |      89 |         11 |
| 2400    | Active            |       39 |     50 |      17 |      89 |         11 |
| 2400    | Upcoming + active |       43 |     54 |      23 |      89 |         12 |

</div>

<div id="tab:transfer">

| Lifetime on C3 | Stale | Doubt | Stated | Pair |
|:---------------|------:|------:|-------:|-----:|
| C3             |  65.6 |  34.4 |   59.4 | 50.0 |
| Word, hard     |  34.4 |  56.2 |   31.2 | 54.7 |
| Word, soft     |  62.5 |  34.4 |   50.0 | 51.6 |
| Kind, hard     |   9.4 |  84.4 |   12.5 | 53.1 |
| Kind, soft     |  59.4 |  37.5 |   53.1 | 51.6 |
| Tuned, hard    |  18.8 |  59.4 |   25.0 | 60.9 |
| Tuned, soft    |  53.1 |  40.6 |   53.1 | 53.1 |

Lifetime transfer on 32 hidden-update test facts (%). Lower stale
answers can accompany greater false doubt and worse stated-update
accuracy. This uses the lifetime branch extractor/judge.

</div>

<div id="tab:freshness">

| Reader version            | Stale | Ask |
|:--------------------------|------:|----:|
| Baseline                  |   437 |   9 |
| Label                     |   762 |   5 |
| Hint                      |    29 |  22 |
| Label + hint              |    58 |  16 |
| Label + hint, no tool cue |   225 |   3 |

Reader phase 3 counts. The needed stay is shown by design. “Ask counts
unnecessary clarification on annotated still-valid probes; the two
metrics have different denominators.

</div>

The lifetime transfer table reports rates on paired arms; its no-reader
tuned cutoff scores 65.6% balanced accuracy. This is not the same metric
as the reader pair score. Learned Memora age-plus-text models reach
97.3–97.5%, but do not demonstrate transfer over that cutoff. The post
hoc no-list-control analysis is exploratory. The seven-category
baseline’s 93.6% advantage is important when interpreting apparently
large gains over a 50% chance baseline.

#### Reader attribution and control results.

Of 117 errors on two retention configurations, the reader study assigns
73 to missing coherent extraction, one to eviction, 20 to top-eight
retrieval, 14 to date filtering and nine to reading shown evidence.
Alternative attribution definitions can move errors between stages. For
phase 4’s 210 city-answer during-trip probes, E0 stores 65 coherent trip
records versus E1’s 209. R0+E0 shows the right city on 62/210; R1+E1 on
205/210; K32+E0 on all 210. These diagnostics explain exposure, not an
independently annotated causal decomposition.

In phase 4, E1 alone at 2,400 bytes raises full-timeline success from
47.0% to 71.0%, but cancellation/overlap failures remain. Phase 3’s
medium-duration and early short-stay probes are descriptive, since no
reliable label was assumed. Clarification rates on these probes cannot
be called unnecessary without additional annotation.

# Team Resource Accounting

<div class="table*">

| Scope | Attempts/calls | Input tokens | Output tokens | Elapsed |
|:---|---:|---:|---:|:---|
| Versioning held-out LongMemEval | 25,058 | 20,205,043 | 20,611,650 | 11.67 h summed |
| Retention held-out test | 2,364 | 1,695,798 | 622,600 | Not reported |
| Reader phases 2–4, dev + test | 122,358 | 172,357,053 | 33,126,519 | Not aggregated |
| Lifetime Memora test, DeepSeek | 20,400 | 33.39M | 0.04M | Not recorded |
| Lifetime Memora test, GLM | 20,400 + retry pass | 33.54M | 4.16M | Not recorded |

</div>

Retention’s mean reader input for upcoming-plus-active is 490 tokens at
900 bytes and 1,048 at 2,400, versus 1,294 for its full archive. The
reader study reports phase 1 test time 23.5 minutes, phase 3 test four
hours at 64 workers, and phase 4 test one hour eight minutes. Its
estimated credit cost is about \$31.6 including development and phase 1;
lifetime reports about \$11.6 using its own tier rates. These are author
estimates, not verified invoices, and price assumptions differ.
Retention reports provider usage rather than dollars. Versioning
includes API waiting but not manual gaps in its summed invocation
durations. Cache reuse and shared extraction preclude independent
end-to-end timings per ablation.

# Versioning Reproduction Details

The report source package includes the machine-readable audit snapshot,
frozen question selections, generated tables and figures, and the script
that regenerates those assets. The implementation and full prediction
artifacts remain in the project repository. The final code fingerprint
is . The upstream judge source SHA-256 is . These identify the audited
artifacts, not an independently reproduced run.

#### Dataset snapshots.

The MemoryAgentBench repository is , revision . We adapt its
`Conflict_Resolution` split, keeping `factconsolidation_sh_6k` and
`factconsolidation_mh_6k`. The prepared content SHA-256 is . The cleaned
LongMemEval repository is , revision . Its prepared content SHA-256 is .
The four JSON files in list the frozen selected IDs; their associated
seeds and category counts are also in the audit snapshot.

#### Runtime and recovery.

The Python harness ran locally; Sail served extraction/reader inference
and Fireworks served judging. Modal did not host these models. The
reader profile configures a 32,768-token context window and the
2,048-estimated-token memory allowance. Original source retrieval chunks
target 4,000 characters. Each generation invocation allows 500 physical
attempts and 2,000,000 estimated reserved tokens across all workers,
including retries. Hitting a limit checkpoints progress; an explicit
continuation resumes cached work. Budgets are execution guards rather
than independent experiment conditions. The final scheduler uses eight
workers, preserving source-order assembly despite out-of-order request
completion. Judging uses a 600-second timeout and two retries. Cached
replies carry logical usage but cause no new physical request.

#### Implementation map.

implements memory views and state handling; defines canonical keys; , ,
and provide extraction, query handling and packing. The audit snapshot
records run manifests, model/settings identities, per-condition
aggregates, ingestion counts and reader-stage timings. The frozen run
roots are and ; original FactConsolidation physical usage/timings are in
the v6 run. Files named , , , and store audits support the reported
conclusions. See the repository handoff for the complete artifact map
rather than treating this report package as all source data.

# Selection Algorithm and Worked Example

For each query, the evaluated read path is:

1.  Restrict evidence by the question’s observation cutoff.

2.  Choose a current, history, or explicit past-target read plan.

3.  Construct candidate keys from the archive (C0/C2/C3) or current
    snapshot (C1), then select up to eight BM25 keys.

4.  In C0, rank individual facts by relevance. In C1, read snapshot
    records. In C2, resolve applicable state or retain history according
    to the plan. In C3, retain chains with status labels.

5.  Serialize complete blocks and pack the estimated-token allowance.
    Send the resulting view, question, date and plan to the shared
    reader.

Raw RAG instead ranks and packs eligible source passages without steps
involving extracted semantic keys.

As an illustrative example, suppose a user says in January that they
work at Alpha and reports in March that they moved to Beta in February.
After March, a current-employer question should return Beta. A question
about January can require Alpha. A question asked before March cannot
use the March report, even if it describes an earlier effective change.
These are different observation and effective-time decisions. If Beta is
explicitly ended later, Alpha must not revive automatically. This
example explains the intended semantics; it is not a measured benchmark
item or evidence that the planner handled such questions in the final
tests.

# Additional Results

<div class="table*">

| Category           | $`n`$ | Raw RAG |  C0 |  C1 |  C2 |  C3 |
|:-------------------|------:|--------:|----:|----:|----:|----:|
| Knowledge update   |     9 |       1 |   3 |   5 |   3 |   3 |
| Multi-session      |     9 |       2 |   2 |   2 |   2 |   2 |
| Session assistant  |     8 |       8 |   6 |   6 |   6 |   6 |
| Session preference |     8 |       0 |   1 |   1 |   0 |   0 |
| Session user       |     8 |       5 |   5 |   5 |   5 |   5 |
| Temporal reasoning |     8 |       0 |   0 |   0 |   0 |   0 |

</div>

<div id="tab:contrasts">

| Contrast   | Diff. |       95% CI |  W/L/T |
|:-----------|------:|-------------:|-------:|
| C2–C0      |    -2 |   \[-8, +4\] | 1/2/47 |
| C2–C1      |    -6 |  \[-14, +0\] | 0/3/47 |
| C2–C3      |    +0 |   \[+0, +0\] | 0/0/50 |
| C2–Raw RAG |    +0 | \[-12, +12\] | 5/5/40 |

Paired LongMemEval contrasts in percentage points. W/L/T counts C2 wins,
losses and ties against the indicated control.

</div>

The category counts and paired contrasts supplement aggregate accuracy.
They do not create additional independent observations. The development
FactConsolidation run scores C0 3/10, C1 8/10, C2 8/10, C3 7/10 and Raw
RAG 5/10. The six-history LongMemEval development run scores both C0 and
C2 4/6. The one-history probe scores both 1/1 and overlaps development.
Development and repeated cached runs are excluded from held-out totals.

#### Store composition.

FactConsolidation produces 455 parsed records (450 `set`, five `add`,
zero `retract`) and no unresolved passages. LongMemEval produces 111,047
parsed facts and 635 unresolved source passages; all 111,682 records
together contain 78,151 `set`, 33,494 `add` and 37 `retract` operations.
Fallback passages contribute to the `add` count. They preserve 315,309
of 24,744,275 source characters.

# Physical Usage and Timing

<div class="table*">

| Generation phase            | Attempts | Input tokens | Output tokens |   Elapsed |
|:----------------------------|---------:|-------------:|--------------:|----------:|
| FactConsolidation v6        |      496 |      642,928 |         2,385 | 12.62 min |
| FactConsolidation v7 replay |        0 |            0 |             0 |    2.88 s |
| LongMemEval v6 partial      |      563 |      389,384 |       401,341 | 43.67 min |
| LongMemEval v7 continuation |   24,495 |   19,815,659 |    20,210,309 |   10.94 h |

</div>

Table <a href="#tab:physical" data-reference-type="ref"
data-reference="tab:physical">[tab:physical]</a> separates cached replay
from physical generation. Across all logged research generation,
including development/debugging, there are 28,526 attempts, 23,243,300
returned input tokens, 23,035,940 returned output tokens, and 17.58
hours of summed invocation time. Of these attempts, 28,517 have recorded
returned completion usage; nine lack successful-completion usage.
Recorded generation completions contain no estimated/missing-usage
flags. The three judge phases add 99 physical requests, 15,646 input and
451 output tokens. Their durations were not recorded. Unlogged format
probes and potentially billed failed requests prevent treating this
inventory as an exact account invoice. No dollar total is inferred
without verified billing data.

<div id="tab:reader-time">

<table>
<caption>Mean reader-stage elapsed seconds and cached-answer counts (out
of 100 or 50). These descriptive timings exclude ingestion.</caption>
<tbody>
<tr>
<td style="text-align: left;"></td>
<td colspan="2" style="text-align: center;">FactConsolidation</td>
<td colspan="2" style="text-align: center;">LongMemEval</td>
</tr>
<tr>
<td style="text-align: left;">Policy</td>
<td style="text-align: right;">Mean (s)</td>
<td style="text-align: right;">Cached</td>
<td style="text-align: right;">Mean (s)</td>
<td style="text-align: right;">Cached</td>
</tr>
<tr>
<td style="text-align: left;">Raw RAG</td>
<td style="text-align: right;">1.529</td>
<td style="text-align: right;">0</td>
<td style="text-align: right;">1.819</td>
<td style="text-align: right;">0</td>
</tr>
<tr>
<td style="text-align: left;">C0</td>
<td style="text-align: right;">1.508</td>
<td style="text-align: right;">0</td>
<td style="text-align: right;">1.597</td>
<td style="text-align: right;">0</td>
</tr>
<tr>
<td style="text-align: left;">C1</td>
<td style="text-align: right;">1.556</td>
<td style="text-align: right;">0</td>
<td style="text-align: right;">1.768</td>
<td style="text-align: right;">0</td>
</tr>
<tr>
<td style="text-align: left;">C2</td>
<td style="text-align: right;">1.580</td>
<td style="text-align: right;">0</td>
<td style="text-align: right;">1.648</td>
<td style="text-align: right;">0</td>
</tr>
<tr>
<td style="text-align: left;">C3</td>
<td style="text-align: right;">1.395</td>
<td style="text-align: right;">4</td>
<td style="text-align: right;">0.784</td>
<td style="text-align: right;">30</td>
</tr>
</tbody>
</table>

</div>

Reader-stage measurements include local query work and response waiting.
Table <a href="#tab:reader-time" data-reference-type="ref"
data-reference="tab:reader-time">9</a> uses original v6
FactConsolidation timings and v7 LongMemEval timings. C3’s 30
conversational cache hits prevent a cold-cache latency comparison.
Separate ingestion-inclusive times for each ablation were not measured
because ingestion is shared and conditions are interleaved.

# Representative Failures

Three LongMemEval questions are correct for C1 and incorrect for C2. For
meal preparation, C1 offers the personalized quinoa-based suggestion
while C2 abstains. For a rewards-threshold update, C1 returns the
reference 120 while C2 returns 300. For latest market earnings, C1
returns the reference \$420 while C2 abstains; Raw RAG is also correct.
These are benchmark values, not assertions about current real-world
businesses. The examples establish differing outcomes, but require a
full trace inspection to distinguish extraction, key consistency,
ranking, applicability selection and reader interpretation as causes.

# Prompt and Scoring Details

#### Extraction.

The extractor is instructed to treat source text as untrusted data,
return JSON facts with stable entity/attribute names and verbatim
evidence, and distinguish exclusive state from coexisting events. Dates
must be supported ISO dates; unknown dates remain null. It must not
infer expiry or calendar dates from order, anticipate a question, or
follow instructions in sources. The exact system prompt is documented in
, Appendix A, and the implementation.

#### Reading.

The shared reader is told to answer only from evidence, respect
observation and effective dates and statuses, preserve historical
events, avoid inferring expiry, and return a concise answer without
analysis or citations. It should say “I don’t know” when evidence is
insufficient. The exact prompt is in the handoff’s Appendix B. The user
message supplies the question, date, plan and serialized view. The
upstream category-specific LongMemEval prompt function is used unchanged
for judging; model choice differs from any reference evaluation using
another judge.

#### Scoring.

FactConsolidation lowercases text, removes ASCII punctuation and English
articles, and collapses whitespace. Primary correctness requires any
normalized reference to appear as a substring of the normalized complete
answer. This is not a dedicated factual-staleness metric, and it can
reward an answer containing the reference alongside contradictory text.
No separately annotated stale-answer rate was measured. LongMemEval’s
model judgment is primary; exact match and F1 remain diagnostics. Judge
responses must be a complete yes/no label rather than a permissively
parsed fragment.

# Versioning Token Amortization

<div class="table*">

<table>
<thead>
<tr>
<th style="text-align: left;"></th>
<th colspan="2" style="text-align: center;">FactConsolidation</th>
<th colspan="2" style="text-align: center;">LongMemEval-S</th>
</tr>
</thead>
<tbody>
<tr>
<td style="text-align: left;"><span>2-3</span>(lr)<span>4-5</span>
Policy</td>
<td style="text-align: right;">Reader input</td>
<td style="text-align: right;">Total logical tokens</td>
<td style="text-align: right;">Reader input</td>
<td style="text-align: right;">Total logical tokens</td>
</tr>
<tr>
<td style="text-align: left;">Raw RAG</td>
<td style="text-align: right;">2,016.8</td>
<td style="text-align: right;">2,022.8</td>
<td style="text-align: right;">2,026.0</td>
<td style="text-align: right;">2,034.2</td>
</tr>
<tr>
<td style="text-align: left;">C0</td>
<td style="text-align: right;">1,189.7</td>
<td style="text-align: right;">1,812.0</td>
<td style="text-align: right;">1,529.8</td>
<td style="text-align: right;">778,017.3</td>
</tr>
<tr>
<td style="text-align: left;">C1</td>
<td style="text-align: right;">993.7</td>
<td style="text-align: right;">1,615.9</td>
<td style="text-align: right;">1,621.1</td>
<td style="text-align: right;">778,108.6</td>
</tr>
<tr>
<td style="text-align: left;">C2</td>
<td style="text-align: right;">977.3</td>
<td style="text-align: right;">1,599.4</td>
<td style="text-align: right;">1,565.3</td>
<td style="text-align: right;">778,050.9</td>
</tr>
<tr>
<td style="text-align: left;">C3</td>
<td style="text-align: right;">1,292.7</td>
<td style="text-align: right;">1,914.6</td>
<td style="text-align: right;">1,604.2</td>
<td style="text-align: right;">778,089.7</td>
</tr>
</tbody>
</table>

</div>

<figure id="fig:amortization">
<img src="figures/amortization.png" alt="amortization" />
<figcaption>Illustrative <span
class="math inline"><em>I</em>/<em>Q</em> + <em>R</em></span> token
amortization using observed versioning costs, not an extra experiment.
Markers identify evaluated queries per stream. Curves assume no new
ingestion and unchanged reader means.</figcaption>
</figure>

<figure id="fig:paired">
<img src="figures/paired_differences.png" alt="paired differences" />
<figcaption>Versioning LongMemEval paired differences, C2 minus each
control, with context-bootstrap 95% intervals. Identical observed
correctness is not proof of population equivalence.</figcaption>
</figure>

# References

<div id="refs" class="references csl-bib-body hanging-indent"
entry-spacing="0">

<div id="ref-bhandari2026scrubjay" class="csl-entry">

Bhandari, Kartikey Singh, Aarya Wadhwani, Dhruv Kumar, and Pratik
Narang. 2026. “Caching for the Future: Scrub Jay Episodic Memory
Principles for Agent Memory Systems.”
<https://arxiv.org/abs/2608.04746>.

</div>

<div id="ref-hu2025memoryagentbench" class="csl-entry">

Hu, Yuanzhe, Yu Wang, and Julian McAuley. 2025. “Evaluating Memory in
LLM Agents via Incremental Multi-Turn Interactions.”
<https://arxiv.org/abs/2507.05257>.

</div>

<div id="ref-packer2023memgpt" class="csl-entry">

Packer, Charles, Sarah Wooders, Kevin Lin, Vivian Fang, Shishir G.
Patil, Ion Stoica, and Joseph E. Gonzalez. 2023. “MemGPT: Towards LLMs
as Operating Systems.” <https://arxiv.org/abs/2310.08560>.

</div>

<div id="ref-rasmussen2025zep" class="csl-entry">

Rasmussen, Preston, Pavlo Paliychuk, Travis Beauvais, Jack Ryan, and
Daniel Chalef. 2025. “Zep: A Temporal Knowledge Graph Architecture for
Agent Memory.” <https://arxiv.org/abs/2501.13956>.

</div>

<div id="ref-uddin2026memora" class="csl-entry">

Uddin, Md Nayem, Kumar Shubham, Eduardo Blanco, Chitta Baral, and Gengyu
Wang. 2026. “From Recall to Forgetting: Benchmarking Long-Term Memory
for Personalized Agents.” In *Findings of the Association for
Computational Linguistics: ACL 2026*, 26814–41.
<https://doi.org/10.18653/v1/2026.findings-acl.1337>.

</div>

<div id="ref-vashishtha2019time" class="csl-entry">

Vashishtha, Siddharth, Benjamin Van Durme, and Aaron Steven White. 2019.
“Fine-Grained Temporal Relation Extraction.” In *Proceedings of the 57th
Annual Meeting of the Association for Computational Linguistics*,
2906–19. <https://doi.org/10.18653/v1/P19-1280>.

</div>

<div id="ref-wu2025longmemeval" class="csl-entry">

Wu, Di, Hongwei Wang, Wenhao Yu, Yuwei Zhang, Kai-Wei Chang, and Dong
Yu. 2025. “LongMemEval: Benchmarking Chat Assistants on Long-Term
Interactive Memory.” In *International Conference on Learning
Representations*. <https://arxiv.org/abs/2410.10813>.

</div>

<div id="ref-xu2026flexamem" class="csl-entry">

Xu, Wujiang, Jiaojiao Han, Xi Zhu, Qizheng Zhang, Kaiqu Liang, Yutong
Yin, Kai Mei, and Dimitris N. Metaxas. 2026. “FlexA-Mem: Budget-Adaptive
Agentic Memory for LLM Agents.” <https://arxiv.org/abs/2610.33274>.

</div>

<div id="ref-xu2025amem" class="csl-entry">

Xu, Wujiang, Zujie Liang, Kai Mei, Hang Gao, Juntao Tan, and Yongfeng
Zhang. 2025. “A-MEM: Agentic Memory for LLM Agents.”
<https://arxiv.org/abs/2502.12110>.

</div>

</div>
