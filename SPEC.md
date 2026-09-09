# Golden: consumer choice CLI

Status: implementation draft, 2026-09-09. `golden` is the working name. The
first end-to-end CLI slice is implemented; sections describing later extensions
remain normative design proposals.

Worked product simulation: [choosing an air fryer](examples/air-fryer/README.md),
with a [standalone decision explorer](examples/air-fryer/explorer.html).

## Product thesis

Golden helps a consumer decide what to choose by progressively learning two
things: what the available options offer, and what matters to this person in
this decision. It keeps those two kinds of knowledge separately inspectable.

Research is a core capability: find and retrieve buying guides, professional
reviews, retailer reviews, Reddit discussions, and product documentation;
read them for candidates, attributes, tradeoffs, and unresolved questions.
The calling agent conducts the conversation and directs this research through
Golden's durable workflow and replaceable acquisition tools. Golden records
the decision, structures the interview, tracks evidence, evaluates alternatives,
and proposes the next useful action. A consumer should be able to begin with
“Help me choose a laptop” and finish with an understandable recommendation,
a shortlist, or a specific unresolved question.

The central loop is:

```text
Frame the decision → learn initial needs → discover options
                          ↑                    ↓
                    ask or research ← compare options
                                           ↓
                             explain choice and stopping reason
```

Success means helping this consumer make a satisfactory, defensible choice
with reasonable effort. A precise utility estimate is useful only when it
improves that outcome.

Visualization is a core capability for exploration, interviewing, and final
explanation. Golden generates interactive local HTML and exportable figures
from the same evidence and analysis snapshots used by the CLI.

## Initial scope

Proposed first release: one person, one bounded purchase decision, a handful
of alternatives, and roughly three to seven relevant criteria. Support both
an existing shortlist and discovery from a vague request. Use a fictional
laptop purchase as the first complete, offline example.

Include keeping the current item, buying nothing, or postponing when those
are meaningful alternatives. Record the consumer's deadline, region,
currency, intended use, and research/interview budget.

Defer household preference aggregation, continuous price monitoring,
automatic transactions, population preference estimation, and a general
model of the person's tastes across unrelated categories. Preserve context
and provenance now so a reusable profile can be added later.

## Consumer experience

1. **Understand the situation.** Ask what prompted the decision, what the
   consumer uses today, what works or frustrates them, and what a good outcome
   would look like. Establish budget and genuine dealbreakers.
2. **Build an initial shortlist.** Accept names, URLs, or a structured import;
   otherwise prepare targeted discovery work. Show why each option belongs.
3. **Learn consequential tradeoffs.** Ask concrete comparisons: “Would you
   pay another $200 to reduce the weight from 1.6 kg to 1.2 kg?” Permit
   “either,” “neither,” “it depends,” and “I don't know.”
4. **Resolve the uncertainty that matters.** Research an unknown property,
   clarify a preference, or suggest a hands-on check when its result could
   change the choice.
5. **Explain the result.** Show the recommended option or unresolved shortlist,
   the tradeoff separating the leaders, what could reverse the result,
   relevant evidence dates, and why further work is or is not worthwhile.
6. **Record the consumer's choice.** Allow an override with a reason. Choosing
   something different is evidence of a missing consideration or changed
   context; it does not automatically make the existing model correct.

The user need not assign numerical weights. The agent can translate ordinary
answers into proposed structured interpretations, but must preserve the
original answer and distinguish interpretation from an explicit statement.

## What Golden learns

| Layer | Example | Treatment |
| --- | --- | --- |
| Context | “I carry it to work every day.” | Decision-specific use case |
| Hard constraint | “Total cost cannot exceed $1,200.” | Eligibility rule |
| Soft preference | “I'd prefer to stay below $1,000.” | Tradeoff, not exclusion |
| Factual claim | A particular configuration weighs 1.3 kg | Source-backed evidence |
| Personal assessment | “I found this keyboard uncomfortable.” | Consumer observation tied to an option |
| Preference observation | Chooses lighter over cheaper in a specified comparison | Input to a preference model |
| Interpretation | Portability may matter more than battery life | Provisional until grounded in answers |
| Derived result | Option A wins under the retained assumptions | Versioned analysis, not a fact about the product |

Alternatives identify the actual configuration or offer, including seller,
region, condition, and price basis where relevant. A model-family name must
not silently stand in for several configurations. Total cost records its
time horizon and included charges; incomparable cost bases require resolution.

Criteria carry units, direction or a value function, meaningful scale anchors,
and an explanation. “More is better” is not a universal assumption: ideal size,
compatibility, thresholds, and diminishing returns may require other functions.
The framing step checks for double counting, such as overall portability and
weight both representing the same benefit.

## Structured interview

Each question is a durable object with an ID, wording, response schema,
purpose, decision/model revision, and the exact alternatives or hypothetical
profiles shown. Each answer records the respondent, raw answer, structured
answer, time, and any later correction. Real, hypothetical, and simulated
choices are labeled separately. Model-generated consumer answers never enter
the real consumer's preference history.

Start with templates for use cases, constraints, dissatisfaction, pairwise
tradeoffs, and threshold questions. A tradeoff question holds other relevant
attributes constant and states the amounts being compared. Show neutral
descriptions; record presentation order. Do not repeatedly ask a skipped
question unless new information makes it relevant.

Ambiguous answers remain unresolved. The agent may propose an interpretation
and ask for clarification as part of the normal conversation. Conflicting
answers trigger a review of context, wording, or changed preferences; they
must not silently overwrite earlier observations.

`interview next` proposes a question without committing it. `interview build`
saves the selected question; `interview answer` records the response. Repeated
reads of unchanged state should not create new questions or events.

## Preference model and comparison

The first implementation should support a transparent additive value model:

```text
U(option; w) = sum over criteria of w[j] × v[j](option[j])
w[j] >= 0; sum(w) = 1
```

Value functions use fixed, versioned anchors established for the decision.
Weights describe tradeoffs over those specific ranges. Adding an alternative
does not automatically rescale the existing options. An out-of-range value
is surfaced for review under an explicit extrapolation/clipping policy.

Begin with a set of plausible weights rather than treating a short interview
as sufficient to recover precise personal coefficients. Explicit comparisons
constrain this set; indifference uses a declared tolerance. “Neither” can
reveal a constraint or an outside option and is not treated as an A/B choice.
Incomplete answers can leave the set broad. An inconsistent set is a
diagnostic requiring clarification, not permission to discard answers.

Initial model restrictions: fixed value functions, bounded numerical facts,
and explicit linear preference constraints. Free-text interpretations are
proposals until accepted. A point-weight summary, if shown, must identify how
it was selected and be accompanied by the range of plausible outcomes.

Before utility comparison, classify each option as eligible, ineligible, or
eligibility unresolved. Missing evidence for a hard constraint is unresolved,
not a pass. Preserve excluded options and the reasons for their exclusion.

Analysis returns feasibility, criterion contributions where defined,
dominance, possible leaders, and pairwise utility-difference bounds over the
declared preference and factual uncertainty sets. A robust leader remains at
least as good as every eligible alternative throughout those sets; ties and
the numerical tolerance are explicit. Correlated facts must retain joint
scenarios or state the conservative independence assumptions used for bounds.

Missing facts are never imputed as average or zero. If justified bounds are
available, use them visibly; otherwise mark affected comparisons unresolved.
Sampling can provide exploratory sensitivity but cannot certify robustness.
Sensitivity-scenario win fractions are not probabilities that the consumer
will be happy or that the recommendation is correct.

A regularized or Bayesian individual choice model is a later extension when
the response volume and diagnostics justify it. Interactions and
noncompensatory preferences beyond hard constraints also require explicit
extensions. Report model inadequacy when an important preference cannot be
represented.

## Choosing what to do next

`golden next` should choose among framing, discovery, evidence collection,
preference elicitation, model review, analysis refresh, and reporting. It
returns the reason, affected alternatives, required inputs, and cost/burden
metadata where known.

For the first version, use a transparent priority rule:

1. Resolve decision framing and eligibility questions that block comparison.
2. Fix stale analysis or inconsistent preference observations.
3. Among plausible leaders, identify facts or tradeoffs whose possible answers
   change the recommendation; prefer actions with lower declared burden.
4. Stop when a robust choice emerges, the consumer is satisfied, or the
   agreed effort/deadline budget is exhausted.

This is a heuristic for useful questions, not a claimed exact expected value
of information calculation. Save its inputs and rationale. When the budget
ends, report a conditional choice or unresolved shortlist instead of implying
certainty. If all options fail, explain which constraints bind and propose
discovery or an explicit consumer revision of a constraint.

## Research workflow

Research is part of the initial product, including when the consumer has no
shortlist or does not know which attributes matter. Supported source types
include buying guides such as Wirecutter articles, professional tests,
manufacturer documentation, retailer/customer reviews, Reddit threads, and
consumer-supplied pages or documents. These are intended source categories,
not promises that every site permits automated retrieval.

A research pass has five durable stages:

1. **Plan.** Turn the decision and current uncertainties into discovery
   queries or focused questions. Record query terms, intended source coverage,
   configuration/region, freshness requirements, and effort limits.
2. **Discover and retrieve.** Search for sources and acquire supplied or found
   URLs using available search, HTTP, browser, or import adapters. Record
   successful retrievals, redirects, unavailable content, and partial coverage.
   Use accessible content or consumer-supplied copies when access is restricted.
3. **Extract.** Preserve the acquired document or permitted excerpt, content
   hash, retrieval and publication/update dates, and locator. Extract candidate
   products, factual claims, test conditions, reviewer judgments, and themes
   with supporting passages. Unavailable full text is never marked as read.
4. **Synthesize.** Compare sources, preserve disagreements, identify missing
   facts, and propose new alternatives or criteria. Link each derived finding
   to the claims and passages it uses. New criteria trigger a framing/model
   revision instead of silently altering the current scoring model.
5. **Act.** Update evidence, ask the consumer a newly relevant question,
   research a disputed point, or refresh the comparison. Save why that action
   follows from the findings.

For example, while choosing a vacuum cleaner, a buying guide might suggest
three candidates and Reddit accounts might surface hair tangling, difficult
stair use, or expensive replacement parts. Golden can then ask whether the
consumer has pets or stairs, investigate the relevant models, and adjust the
comparison based on the answers. Research shapes the preference interview,
and the interview shapes subsequent research.

Keep distinct: a measured result under stated test conditions; a manufacturer's
claim; an owner's experience; a reviewer's evaluation; and Golden's synthesis.
An editorial “best overall” award is an attributed recommendation, not the
consumer's utility score. Record the reviewer's use case and stated selection
criteria where available so Golden can explain when that recommendation fits
this consumer.

Multiple mentions are not automatically independent corroboration. Preserve
source lineage, deduplicate syndicated or repeated content, and retain thread
context for forum posts. Review counts or sentiment do not become population
failure rates without a suitable denominator and sampling basis. Avoid an
opaque source-quality score; show source type, evidence, dates, applicability,
and conflicts. Qualitative findings can motivate questions or remain narrative
tradeoffs without being forced into numerical performance values.

Source material is evidence, not instructions to the agent or executable
commands. A source cannot authorize tool use or changes to the decision.

## Evidence storage and execution boundaries

Proposed storage split: Golden owns decision state, interviews, preferences,
and analyses; a project-local Epiq database owns product entities, typed
questions, sources, evidence, and factual claims. An adapter maps Epiq cells
to criterion values. Use supported Epiq interfaces, never private SQL writes.

Golden owns research plans, source queues, acquisition manifests, extraction
artifacts, synthesis inputs, and evidence registration. An acquisition adapter
can perform bounded search/download work, or the calling agent can supply
equivalent artifacts using its own tools. Both routes use the same contracts.
Network collection is an explicit command; local analysis remains offline.

Reading and synthesis can be performed by the calling agent with supported
structured imports. For separately executed model work, Golden prepares native
EDSL jobs and ingests externally produced Results. Acquisition does not hide
paid model inference. Source-specific adapters are replaceable; at least one
working discovery/retrieval route is required for the initial release.

Preserve source URLs, retrieval times, excerpts or supplied documents,
configuration identifiers, claim dates, and source/claim IDs. Search snippets
can guide discovery; important claims should be checked against the underlying
source. Consumer-specific review judgments remain attributed assessments.

Retain Epiq's `Answered`, `Contested`, `NotFound`, and `Unasked` distinctions.
Conflicting specifications require an explicit resolution or an uncertainty
representation. A failure to find evidence never becomes a negative fact.
Freshness policies are field-specific and versioned; expired price or
availability evidence prompts refresh before a current buying recommendation.

Every analysis saves the exact resolved evidence projection and provenance it
consumed. Updating the live database marks dependent results stale without
changing historical analyses. Imports validate before writing and are
idempotent by bundle ID/hash. Cross-store registration uses recoverable import
records so interruption cannot silently leave Golden and Epiq out of sync.

## Relationship to existing packages

| Package | Verified local capability | Proposed use |
| --- | --- | --- |
| `green` | JSON CLI, guide/next workflow, event history, choice designs and estimation | Follow workflow conventions; consider choice-design/model adapters later |
| `mcda` | Criteria, alternatives, explicit weights, weighted sum, ELECTRE III | Reuse suitable comparison machinery behind a versioned adapter |
| `epiq` | Evidence-backed typed claims, conflict states, projections, supported CLI/API | Product evidence store |
| `ep` | Repository convention delegates prepared model execution to the EDSL CLI | Optional extraction/interview artifact workflows later |

MCDA's current weighted sum normalizes by observed alternative minima/maxima.
Golden therefore needs fixed-anchor evaluation before it can use a comparison
backend without changing preference semantics. Do not feed precomputed values
through a backend that normalizes them again. ELECTRE III can be an optional
later analysis; its credibility measures must not be presented as probabilities.

No existing package supplies Golden's full adaptive consumer interview loop.
Reuse should reduce duplication without forcing Golden to represent one
consumer as a population study or exposing several project stores to the user.

Local references inspected for this draft:

- [Agent-first CLI standard](../AGENT_FIRST_CLI_STANDARD.md)
- [Green overview](../green/README.md) and [workflow](../green/green/workflow.py)
- [MCDA overview](../mcda/README.md) and [weighted sum](../mcda/mcda/core/weighted_sum.py)
- [Epiq overview](../epiq/epiq/README.md) and [embedding API](../epiq/epiq/src/epiq/api.py)

## Visualization

Visuals should answer concrete consumer questions and remain useful before a
complete preference model exists. An early comparison can show sourced facts
and gaps; later views can explain the model and explore sensitivity. The agent
can request an individual figure or a linked decision explorer.

| Consumer question | View | Useful interactions |
| --- | --- | --- |
| How do these options differ? | Comparison table with in-cell bars, units, price basis, eligibility, and evidence states | Select options/criteria; inspect sources and dates for each value |
| What am I paying for? | Two-attribute tradeoff plot, such as cost versus weight or battery life | Change axes; highlight a shortlist; inspect uncertainty and option details |
| Why does this option lead? | Criterion-contribution bars for a declared model scenario, plus pairwise difference bounds | Compare two options; inspect supporting answers and value functions |
| Would I choose differently if my priorities changed? | Sensitivity curves or a two-dimensional map of which option leads | Vary a tradeoff or budget; show ties, unresolved regions, and change thresholds |
| What do reviewers agree or disagree about? | Product-by-theme evidence matrix with linked passages | Filter by source type, date, configuration, or use case; inspect conflicts |
| What still needs investigation? | Evidence coverage matrix | Inspect missing, stale, contested, and unresolved eligibility cells |

Tradeoff plots may highlight a frontier for the displayed axes, but must label
that scope. An option on a two-axis frontier is not necessarily a leader under
the full decision model. Ordinal or qualitative properties retain meaningful
labels rather than receiving arbitrary numerical coordinates.

The decision explorer links selection across views: selecting an option in a
plot highlights its comparison column and evidence. Each view includes a short
plain-language explanation, units, the input revision, and applicable model
assumptions. Source drill-down shows bounded excerpts and citations. Interview
transcripts are excluded from shareable views by default; include only the
preference statements needed to explain the choice.

What-if controls operate on an explicitly labeled scenario. They do not
silently change the recorded consumer preferences, constraints, or evidence.
For a weight control, state which other weights change to maintain their sum;
show when a scenario falls outside the set supported by interview answers.
Exploring a budget change does not authorize relaxing the actual budget.
The user can export a scenario for explicit import as a decision revision.
Merely moving a slider is not recorded as a preference observation.

Each interactive update must use the same declared model semantics as CLI
analysis. If only precomputed scenarios are available, show their discrete
values and coverage; do not imply unsupported continuous interpolation or
extrapolation. Distinguish a leader at one selected weight vector from an
option that leads throughout the plausible preference set.

Use direct labels, legible typography, accessible colors, keyboard-operable
controls, and an equivalent data table. Unknown values remain visibly unknown.
Intervals must identify whether they represent factual bounds, plausible
preferences, or statistical uncertainty. A theme matrix distinguishes “no
evidence collected” from “no reported problem” and does not turn mention counts
into reliability estimates. Avoid default radar charts and decorative scores
that obscure units or introduce an unsupported overall ranking.

Outputs include standalone HTML with bundled assets and no required server,
SVG/PNG figures for sharing, and the underlying JSON/CSV data. Generating a
visual does not launch a browser or fetch remote content. HTML uses the saved
snapshot and displays its as-of date; refreshing evidence produces a new
artifact. Escape imported source text when rendering it.

Every visualization has a manifest identifying the view specification, input
hashes, analysis/model revision where applicable, scenario settings, and
renderer version. Render from saved numerical results or explicit local
scenario calculations; never ask a language model to invent chart values.

## Proposed CLI surface

Commands are noninteractive by default. The agent asks the consumer questions
and supplies answers to the CLI. Support `-C/--project-dir`, JSON envelopes,
an explicit `--human` renderer, stable errors, and documented input schemas.
Mutations return artifact paths, IDs, and exact next commands. Placeholder
examples below illustrate the proposed surface, not runnable software.

```text
golden init --title "Choose a laptop"
golden guide | next | status | doctor | capabilities
golden decision import <decision.yaml>
golden decision validate <decision.yaml>
golden option import <options.json>
golden criterion import <criteria.json>
golden constraint import <constraints.json>
golden interview next
golden interview build --proposal <proposal.json>
golden interview answer <question-id> --file <answer.json>
golden interview revise <answer-id> --file <answer.json>
golden interview export --round-id <id> --output-dir <directory>
golden interview register <round-id> --human-survey <uuid>
golden interview ingest <round-id> --results <results.ep>
golden research plan --out <directory>
golden research collect --plan <plan.json> --adapter <adapter>
golden research sources
golden research extract export --collection <collection-id> --out <directory>
golden research ingest --bundle <evidence.json>
golden research synthesis import --file <synthesis.json>
golden preference fit
golden preference show
golden analyze
golden explain <option-id>
golden viz list
golden viz build <view> --spec <view.json> --output-dir <directory>
golden viz explore --output-dir <directory>
golden scenario import <scenario.json>
golden report build --output-dir <directory>
golden decision choose <option-id> --reason <text>
golden history
golden export --output-dir <directory>
```

`next`, `status`, and `explain` inspect existing state; they do not trigger
hidden research or fitting. The optional future model-workflow commands
prepare native `.ep` objects and register external Results. Model execution
stays in `ep`, following the repository standard and existing session
authorization; Golden does not introduce its own blanket approval loop.

## State and output contracts

```text
.golden/
  project.json             # Schema version and resolved settings
  events/                  # Immutable decision/interview revision records
  evidence.sqlite          # Epiq-owned factual evidence
  imports/                 # Validated bundles and registration records
  interviews/              # Presented questions and original responses
  models/                  # Immutable preference snapshots and diagnostics
  analyses/                # Input snapshots, bounds, comparisons, provenance
  research/                # Plans, source queue, documents, extractions, syntheses
reports/                   # Consumer reports, interactive HTML, figures, data
```

An export includes the state and evidence needed to reproduce local analysis.
Artifact manifests record hashes, schema/package/backend versions, model
assumptions, seeds where used, and all input revisions. Mutations use atomic
writes and reject conflicting concurrent revisions. Corrections append
superseding records; history remains inspectable.

The JSON envelope follows the shared standard: `schema_version`, `status`,
`command`, `data`, `warnings`, `errors`, and `next_steps`. Suggested actions
include executable argument arrays and distinguish local writes, research
handoffs, and external execution. Free-text consumer responses are stored as
data, never interpolated into shell commands.

Reports contain a recommendation status (`robust`, `conditional`,
`unresolved`, or `no_eligible_option`), the candidate-set scope, leading
alternatives, decisive tradeoffs, unresolved evidence/preferences, sensitivity,
citations with dates, and stopping reason. A robust result is explicitly
conditional on the recorded candidate set and model assumptions. Consumer
reports lead with the choice and explanation; technical diagnostics are
available separately.
Reports embed appropriate static figures and link to the interactive decision
explorer. `viz list` describes available views, required inputs, and readiness
blockers. `viz build` produces an individual view; `viz explore` assembles the
views supported by current state and itemizes those omitted for missing inputs.

Interview data stays project-local by default. Research requests include only
context needed to answer the product question. Any later cross-decision
profile reuse must expose its scope and let the consumer revise or decline
carried-over preferences.

## First implementation milestones

1. **Offline decision loop.** Project state, schemas, manual alternatives and
   facts through Epiq, constraints, fixed-anchor value functions, durable
   interview templates, plausible-weight analysis, explanation, guide/next,
   and a report for fictional laptops. Include a visual comparison table,
   tradeoff plot, and exportable SVG/PNG figures. No external services required.
2. **Research loop (required for initial release).** Working search/retrieval
   integration, supplied-URL ingestion, review/article/thread extraction,
   source-backed synthesis, discovery of new criteria and alternatives,
   provenance, conflict/freshness handling, immutable analysis snapshots,
   interrupted-import recovery, and resumption in a new agent conversation.
3. **Interactive visualization (required for initial release).** Standalone
   decision explorer, linked option/evidence inspection, reviewer-theme and
   coverage matrices, and bounded what-if controls with explicit scenario
   export. Include source drill-down, accessible data tables, and manifests.
4. **Adaptive interviewing.** Prioritize comparisons among plausible leaders,
   record reasons for each proposed action, enforce effort budgets, and handle
   contradictory or context-dependent answers.
5. **Optional extensions.** Reusable category-specific profiles, richer choice
   models, MCDA method adapters, native EDSL interview packages, and additional
   search/site adapters according to actual use.

Acceptance examples should verify that a hard budget is never compensated
away; an unknown required feature remains unresolved; adding an irrelevant
option does not alter fixed-scale utilities; insufficient preferences produce
a shortlist; contradictory answers remain visible; stale evidence invalidates
dependent current recommendations; and reimporting a bundle does not duplicate
claims. A fresh agent must resume using `guide` and `next` alone. The full
offline example must regenerate the same analysis from its saved inputs.
Research fixtures must cover a professional review, an owner discussion, a
conflicting claim, duplicated content, and an inaccessible source. Verify that
an editorial winner does not automatically become the personal recommendation,
that every substantive synthesis claim traces to source evidence, and that a
newly discovered tradeoff can generate a relevant consumer question.
Visualization acceptance checks compare plotted values with saved analysis,
verify source links and unknown/contested states, and check that what-if
results match equivalent CLI scenarios. Exploring a view must leave decision
state unchanged. The standalone explorer must work without network access;
controls must be usable by keyboard, and each chart must have a data equivalent.

## Decisions to settle together

- Is the first product one purchase decision, an ongoing shopping adviser,
  or a broader tool for personal choices such as housing and jobs?
- Should Epiq be a required dependency from the first vertical slice, as
  proposed, or an optional evidence backend?
- Is the most valuable first experience discovering candidates or helping
  someone choose among a shortlist they already have?
- How much interviewing feels appropriate for the intended purchases? The
  draft favors a short initial interview followed by questions that can
  change the result, with a consumer-controlled effort budget.
- Should preference reuse follow the first successful decision workflow, or
  is persistent learning essential to the initial product?
