# Golden workflow guide

Ask the decision maker which constraints would disqualify a product, which criteria affect its value, and how much they can spend. Keep their preferences separate from evidence about the products. Record a source for each product attribute and identify missing values.

The repository’s air-fryer example runs the comparison locally.

```bash
sh examples/air-fryer/run_demo.sh /tmp/golden-air-fryer
```

Inspect the excluded options and the binding constraints first. In the utility-versus-price explorer, vary criterion weights and price sensitivity. Report which choices remain attractive across plausible preferences and which depend on an uncertain attribute.

[Package setup and reference](README.md)
