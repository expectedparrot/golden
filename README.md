# Golden

<p align="center">
  <img src="docs/assets/golden-artwork.png" width="760" alt="Golden artwork: an Expected Parrot evaluating product ratings">
</p>

Golden is an agent-first CLI for evidence-backed consumer decisions. It keeps
product research separate from personal preferences, evaluates hard constraints
before utility, and builds a standalone utility-versus-price explorer.

The design is documented in [SPEC.md](SPEC.md). A worked product simulation is
in [examples/air-fryer](examples/air-fryer/README.md).

Planning a study with Golden? Read the [workflow guide](GUIDE.md) before drafting the plan. It is available before installation.

```bash
uv sync --extra test
uv run golden guide
uv run golden init --title "Choose an air fryer"
uv run golden next
```

All commands emit one JSON envelope. Use `golden --human ...` for concise human
output. Project state is stored under `.golden/`.

## Run the complete example

```bash
sh examples/air-fryer/run_demo.sh /tmp/golden-air-fryer
open /tmp/golden-air-fryer/reports/explorer/index.html
```

The example imports fictional research, checks a hard budget, runs fixed-anchor
additive utility analysis, and produces a utility-versus-price explorer. Moving
criterion weights changes products' horizontal positions; price remains on the
vertical axis. Price sensitivity controls the slope of the indifference lines.

## Main workflow

```bash
golden -C my-decision init --title "Choose a product"
golden -C my-decision decision import decision.json
golden -C my-decision criterion import criteria.json
golden -C my-decision option import options.json
golden -C my-decision constraint import constraints.json
golden -C my-decision preference set preferences.json

# Build a short human interview from saved questions.
golden -C my-decision interview export \
  --round-id priorities_1 --output-dir fielding/priorities_1
ep humanize preview --survey fielding/priorities_1/survey.ep
ep humanize create --survey fielding/priorities_1/survey.ep \
  --name "Product priorities"
golden -C my-decision interview register priorities_1 \
  --human-survey <uuid>
ep humanize responses <uuid> --output fielding/priorities_1/responses.ep
golden -C my-decision interview ingest priorities_1 \
  --results fielding/priorities_1/responses.ep

golden -C my-decision research plan --out plan.json
golden -C my-decision research discover --plan plan.json --out discovered.json
golden -C my-decision research collect --plan discovered.json
# An agent reviews retrieved documents and creates an evidence bundle.
golden -C my-decision research ingest --bundle evidence.json

golden -C my-decision analyze
golden -C my-decision viz explore --output-dir reports/explorer
golden -C my-decision report build --output-dir reports
golden -C my-decision next
```

`research discover` and `research collect` are the explicit network boundaries.
Analysis, evidence inspection, visualization, and reporting remain local.

Golden saves and verifies a native EDSL `Survey`. It does not publish the
survey itself. `ep humanize` owns preview, creation, authentication, respondent
links, and response retrieval. Ingestion validates the complete response grid
before writing any answers and records the round, source Results hash, project
revision, and preference revision with each answer.

Criteria use fixed scales:

```json
{"id":"capacity","name":"Usable capacity","unit":"qt","low":2,"high":10,"direction":"max"}
```

Preference entries accept a point weight and optional plausible bounds:

```json
{
  "capacity":{"weight":40,"min":30,"max":50},
  "cleaning":{"weight":60,"min":50,"max":70},
  "$price":{"utility_per_currency":0.35}
}
```

Golden enumerates range endpoints and midpoints as transparent sensitivity
scenarios. A recommendation is `robust` only when the same eligible option
leads in all enumerated scenarios and no option remains unresolved.

## License

Golden is released under the [MIT License](LICENSE).

## Development

```bash
pytest -q
ruff check golden tests
uv build
```
