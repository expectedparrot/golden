# Worked simulation: choosing an air fryer

This is a product-flow simulation for Golden. Products, prices, reviews, URLs,
quotes, and research results are fictional. The example shows how Golden would
work; it is not shopping advice.

## 1. The consumer starts with a vague request

> **Consumer:** I want a new air fryer. Ours is too small and annoying to
> clean. I don't know what to buy.

The agent initializes a project and records the statement verbatim:

```bash
golden init --title "Choose a new air fryer"
golden interview answer situation --file answers/situation.json
golden next
```

Golden does not yet ask for numerical weights. It proposes four framing
questions because their answers substantially change which products belong in
the candidate set.

> **Golden via the agent:** How many people do you normally cook for, and what
> do you make most often?
>
> **Consumer:** Two adults and two children. Mostly vegetables, chicken, and
> frozen snacks. Sometimes I want chicken and vegetables at the same time.

> **Golden:** Is fitting two foods at once more important than being compact?
>
> **Consumer:** I would like two foods at once, but I don't want a huge thing
> permanently taking over the counter.

> **Golden:** What is your comfortable budget, and is there a hard maximum?
>
> **Consumer:** Around $150. I could go to $200 for a clear improvement.

> **Golden:** What made cleaning the current fryer annoying?
>
> **Consumer:** Grease gets trapped around the basket. I want removable parts
> that can go in the dishwasher.

Golden proposes this interpretation for review:

| Kind | Proposed interpretation |
| --- | --- |
| Hard constraint | Total current price at or below $200 |
| Hard constraint | Removable food-contact parts are dishwasher-safe |
| Use case | Family of four; vegetables, chicken, and frozen food |
| Soft preference | Around $150 is preferable |
| Soft preference | Cook two foods concurrently |
| Soft preference | Easy cleaning |
| Soft preference | Avoid excessive counter space |

The consumer accepts the interpretation. “Around $150” remains a soft
preference, so a $170 product is not incorrectly excluded.

## 2. Golden plans broad research

There is no shortlist. `golden next` recommends discovery rather than another
preference question:

```json
{
  "stage": "candidate_discovery",
  "recommendation": "research",
  "reason": "No candidate set exists; household size and simultaneous cooking distinguish relevant product formats.",
  "questions": [
    "Which current air fryers under $200 suit four people?",
    "Which offer independent cooking zones?",
    "What are their exterior dimensions and dishwasher-safe parts?",
    "What cleaning, noise, and cooking-evenness issues recur in reviews?"
  ],
  "source_mix": [
    "manufacturer specifications",
    "professional comparative reviews",
    "retailer owner reviews",
    "Reddit owner discussions"
  ]
}
```

The research collector finds 31 pages. It retrieves 27, records two pages as
blocked, one as removed, and one as a duplicate syndicated review. Golden does
not describe the blocked pages as read.

The extraction pass yields seven plausible products. Three are excluded with
retained reasons: one costs $229, one has no documented dishwasher-safe
basket, and one is a compact two-person model. Four enter the working set:

| Fictional candidate | Format | Current price | Capacity | Counter width | Dishwasher-safe parts |
| --- | --- | ---: | ---: | ---: | --- |
| Hearth Crisp 6 | Single basket | $119 | 6 qt | 11.5 in | Confirmed |
| DuoCook Flex 9 | Divided basket | $179 | 9 qt | 15.0 in | Confirmed |
| TwinBite 8 | Two drawers | $159 | 8 qt | 16.5 in | Confirmed |
| OvenAir Mini 12 | Toaster-oven style | $189 | 12 qt | 17.5 in | Confirmed |

These specification claims have manufacturer or retailer evidence. Price and
availability are dated. Capacity labels are preserved but Golden warns that
nominal quarts are not directly comparable across different basket shapes.

## 3. Research changes the interview

Golden synthesizes the review corpus without treating mentions as failure
rates:

| Finding | Evidence pattern | Status |
| --- | --- | --- |
| Hearth Crisp is simple to clean | Two professional reviews and several owners describe an unobstructed basket | Corroborated qualitative assessment |
| DuoCook can run two foods separately | Manufacturer documentation and hands-on review agree | Answered |
| DuoCook's divider area may trap grease | One professional review and three owner accounts mention it | Credible concern, incidence unknown |
| TwinBite is wide but separates foods well | Specifications and comparative tests agree | Answered |
| OvenAir holds more flat food but takes longer to clean | Two professional reviews agree; owner reports are mixed | Contested in degree |
| OvenAir is louder | One review reports this; no comparable measurement found | Weak evidence |

One source calls OvenAir Mini 12 “best overall,” but its scoring places strong
weight on toast and baking. Golden records that editorial judgment and does
not turn it into the consumer's recommendation.

The plausible leaders are now Hearth Crisp, DuoCook, and TwinBite. OvenAir is
eligible but weak for this consumer's stated use. The most useful unresolved
tradeoff is whether simultaneous cooking is worth extra cost and counter
space.

> **Golden:** Imagine these two choices are equally easy to clean. Would you
> prefer a compact single-basket fryer for $119, which may require cooking the
> chicken and vegetables in sequence, or a 3.5-inch-wider divided fryer for
> $179 that can finish them together?
>
> **Consumer:** I would pay the extra $60. We currently avoid using the fryer
> for full dinners because everything finishes at different times.

This answer constrains the preference model. It does not establish that every
dual-zone fryer is worth $60 more; the exact comparison and held-constant
assumptions remain attached to the answer.

The same question can be fielded to the actual consumer through EDSL:

```bash
golden -C air-fryer interview build \
  --proposal examples/air-fryer/fixtures/tradeoff-question.json
golden -C air-fryer interview export \
  --round-id tradeoffs_1 \
  --questions dual_zone_tradeoff \
  --output-dir air-fryer/fielding/tradeoffs_1
ep humanize preview --survey air-fryer/fielding/tradeoffs_1/survey.ep
ep humanize create --survey air-fryer/fielding/tradeoffs_1/survey.ep \
  --name "Air fryer tradeoff"
golden -C air-fryer interview register tradeoffs_1 --human-survey <uuid>
ep humanize responses <uuid> \
  --output air-fryer/fielding/tradeoffs_1/responses.ep
golden -C air-fryer interview ingest tradeoffs_1 \
  --results air-fryer/fielding/tradeoffs_1/responses.ep
```

Golden prepares and validates the native `.ep` objects. The `ep` CLI owns the
external human-survey creation and response download. Each imported answer is
linked to this question wording, presentation order, interview round, project
revision, preference snapshot, and Results-package hash.

Golden then asks about the distinction between the two dual-zone candidates:

> **Golden:** TwinBite is $20 cheaper and has truly separate drawers, but it is
> 1.5 inches wider. DuoCook has a removable divider that can make one large
> basket. Which sounds more useful?
>
> **Consumer:** The removable divider. I sometimes cook a whole chicken. An
> extra $20 is fine. Fifteen inches wide fits where the current appliance is.

This produces a new contextual threshold: width at or below 15 inches is much
more convenient. Golden asks whether 15 inches is a hard physical limit. The
consumer says 17 inches would fit but require rearranging the counter, so it
remains a sharp soft preference rather than a false constraint.

## 4. Focused research tests the emerging leader

DuoCook now leads, but cleaning was an original pain point and the research
found a divider-related concern. `golden next` therefore recommends focused
research instead of stopping:

```json
{
  "recommendation": "research",
  "target": "duocook_flex_9.cleaning",
  "reason": "DuoCook is the provisional leader, but an unresolved concern bears directly on a high-priority dissatisfaction.",
  "stop_condition": "Enough evidence to characterize cleaning effort relative to TwinBite, or the research budget is exhausted."
}
```

The pass retrieves the manual, a cleaning demonstration, two long-term owner
reviews, and relevant comments from three discussion threads. It establishes
that the divider and crisper plate are removable and dishwasher-safe. Several
owners still wipe a narrow channel after greasy food. The result is recorded
as a small recurring inconvenience, not a defect rate.

> **Golden:** DuoCook's removable parts are dishwasher-safe, but some owners
> report wiping a narrow divider channel after greasy meals. TwinBite's two
> drawers avoid that channel but create twice as many large pieces to wash.
> Does either sound unacceptable?
>
> **Consumer:** No. That sounds much better than what I have now.

## 5. Golden compares the options

Golden uses fixed criterion scales, explicit constraints, and a set of
preference weights consistent with the interview. The values below are a
compact display of that versioned model; they are not review-site ratings.

| Candidate | Eligibility | Typical price | Two-food flexibility | Cleaning fit | Counter fit | Plausible overall position |
| --- | --- | ---: | --- | --- | --- | --- |
| Hearth Crisp 6 | Eligible | $119 | Weak | Strong | Strong | Loses when simultaneous cooking matters as stated |
| DuoCook Flex 9 | Eligible | $179 | Strong; divider removable | Good, with narrow-channel caveat | Good; 15 in | Leads throughout the retained plausible-weight set |
| TwinBite 8 | Eligible | $159 | Strong; separate drawers | Good; more pieces | Fair; 16.5 in | Could lead only if price receives more weight than interview supports |
| OvenAir Mini 12 | Eligible | $189 | Moderate | Fair/contested | Weak; 17.5 in | Dominated for the recorded use case under current evidence |

The saved analysis says DuoCook is a **robust leader within the current
candidate set and recorded model**. This is narrower than claiming it is the
objectively best air fryer. Price evidence is seven days old, so the final
purchase check still needs current price and availability.

## 6. Visualization and what-if exploration

Golden builds a standalone decision explorer:

```bash
golden viz explore --output-dir reports/air-fryer-explorer
```

The opening view plots weighted non-price utility on the horizontal axis and
price on the vertical axis. Preference sliders for two-food flexibility,
cleaning, and counter fit move products horizontally; observed prices remain
fixed. A price-sensitivity control changes the slope of parallel indifference
lines. The best attainable line passes through the product with the highest
attribute utility net of its price penalty. The linked table shows the exact
values behind the plot.

The consumer moves a “keep price near $150” control. The visualization labels
this as an exploratory scenario:

```text
Recorded preferences             → DuoCook Flex 9 leads
Stronger preference below $150   → TwinBite 8 becomes competitive
Hard maximum changed to $160     → DuoCook becomes ineligible; TwinBite leads
Counter width hard maximum 15 in → TwinBite and OvenAir become ineligible
```

Moving the control does not alter the recorded budget. If the consumer wanted
to adopt the $160 hard maximum, Golden would export and explicitly import that
scenario as a decision revision.

## 7. Recommendation

> **Golden:** Choose **DuoCook Flex 9**, provided its current delivered price
> remains at or below your $200 maximum.
>
> It best matches the reason you are replacing your current fryer: it can cook
> two foods on separate settings, while its removable divider also creates
> space for a larger item. Its 15-inch width fits the space you described. The
> removable parts are documented as dishwasher-safe. Research did find that a
> narrow divider channel sometimes needs wiping after greasy food, but you said
> that was acceptable.
>
> **TwinBite 8** is the fallback if DuoCook's delivered price rises above $200,
> or if seeing DuoCook in person makes its cleaning channel objectionable. It
> costs less and has separate drawers, but it is wider and cannot turn into one
> large basket.
>
> Before purchase, verify the exact model/configuration, delivered price,
> return policy, and dishwasher-safe components on the current seller page.

The report includes the source list, retrieval dates, unresolved claims, the
consumer answers that drove the distinction, and this stopping reason:

```text
Stop: a robust leader exists under the recorded candidate set and plausible
preferences; remaining uncertainty is a low-cost point-of-purchase check.
```

The consumer can record the eventual action:

```bash
golden decision choose duocook_flex_9 \
  --reason "Best combination of dual cooking, flexible basket, and counter fit"
```

If the consumer instead buys TwinBite after seeing both in a store, Golden
records that choice and asks what changed. “The DuoCook controls felt awkward”
would become a new personal assessment and evidence that control usability was
missing from the original model.

## What this example exercises

- Candidate discovery from a vague request
- Broad and focused research passes
- Professional, manufacturer, retailer, and forum evidence
- Inaccessible and duplicate sources
- A reviewer's “best overall” choice separated from personal preference
- Research findings that generate interview questions
- Hard constraints separated from sharp soft preferences
- A plausible preference set rather than unjustified exact weights
- Source-backed qualitative findings without fake failure rates
- A robust, conditional recommendation with a fallback
- Linked comparison, evidence, and what-if visualization
- A recorded stopping reason and a final purchase-time verification step
