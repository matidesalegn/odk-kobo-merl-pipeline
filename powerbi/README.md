# Power BI as code

The semantic model is TMDL text and the report is PBIR text. Python writes both, so nobody needs Power BI Desktop
to change them.

| File | What it does |
| --- | --- |
| `tools/build_model.py` | Writes the model from `config/indicators.yaml` and one list of tables |
| `tools/build_report.py` | Writes the six report pages |
| `tools/expected_values.py` | Works out the answers for the DAX tests in DuckDB |
| `tools/check_model.py`, `tools/validate_report.py` | Checks without Power BI |
| `tools/tmdl-check/` | Reads the model with Microsoft's own library |
| `tools/publish.py` | Publishes to a workspace you control, through the Fabric REST API |
| `tools/run_dax_tests.py` | Runs the DAX tests against the published model |
| `tools/preview.py` | Draws a layout preview. This is not Power BI. |

## What was checked, and what was not

| Check | State on 23 December 2026 |
| --- | --- |
| Microsoft's TmdlSerializer reads the model | Passed: 24 tables, 73 measures, 28 relationships, 4 roles |
| Report files against Microsoft's published JSON schemas | Passed, 69 files |
| Every field in a visual exists in the model | Passed, 120 fields |
| The exported files give the expected answers, worked out with pandas | Passed |
| **DAX tests in Power BI** | **Not run.** The build machine could not reach Power BI. |
| **Refresh, region roles and the look of the report in Power BI** | **Not checked yet** |

`preview.pdf` and the pictures in `docs/images` are drawn by `preview.py` with the same layout and the same files.
They are not screenshots.

## Publish it

The model reads the CSV files in `exports/` through the parameter `DataBaseUrl`. The refresh works only when that
address can be read without a sign-in. So make the repository public first, or give another public address with
`--data-url`.

```bash
az login --use-device-code --allow-no-subscriptions
uv run python powerbi/tools/publish.py --workspace "MERL Portfolio"
export PBI_ACCESS_TOKEN=$(az account get-access-token --resource https://analysis.windows.net/powerbi/api --query accessToken -o tsv)
uv run python powerbi/tools/run_dax_tests.py --dataset <semantic model id>
```

A workspace needs a Power BI Pro or trial licence. After publishing, test a role with **Security**, then **Test as
role**. The Northern region should show a mean index of 74.1 for supported facilities at the endline.

## The model

- Facts hold sums and weights by district or by facility type, so a total or a filter gives the right weighted
  mean. No fact is about one facility.
- `Actual` follows the scope of the indicator: supported facilities or all sampled ones.
- A count has no regional target, so its target is blank when only some regions are in view.
- The region roles filter districts, facility types and enumerators. The national tracking table, the data quality
  assessment and the evaluation stay visible to every role.
- The map is an SVG picture that a DAX measure draws from the district outlines.
