# Task: upgrade the forecasting model beyond XGBoost

> Status: done on 16 Nov 2026. Results are in `docs/DEEP_MODELS_RESULTS.md`.

## Why
After the mid-exam (late Oct 2026) the supervisor, Dr. Hamid, was not satisfied with XGBoost.
He asked for stronger, deeper models, and named CNN as an example. This task adds deep-learning
forecasters to MedStock AI and compares them fairly with what exists.

## What exists today
- `2_Website/ai_forecast.py` trains one pooled XGBoost model on growth features, backtests it
  against Naive and Moving Average on the last 3 months, picks the lowest WAPE, retrains on all
  months, and saves 3 months of forecasts per medicine to the `Forecasts` table.
- Current result: XGBoost WAPE 2.93%, Naive 5.32%, Moving Average 5.50% (MAE 14.5 / 26.3 / 27.2).
- The "Run AI forecast" button on `/forecasts` calls `ai_forecast.run(conn)` inside the web request.
- `v_stock_status` (see `1_Database/04_ai_forecast_view.sql`) prefers forecasts whose `Model` is in a
  hard-coded list of names. Alerts, suggested orders and reports all read that view.
- `tests/test_system.py` has 23 passing tests. T18–T21 cover the model and assume 60 saved forecasts.

## The real obstacle: data
`Demand_History` holds 240 rows: 20 medicines × 12 months of 2025. The 20 series are scaled copies
of one shape. A CNN or LSTM cannot learn anything useful from that, and will likely lose to XGBoost.
A deeper model only makes sense with more data, so data comes first.

1. Look in `data/` for a larger dataset the user has placed there. If the folder is empty or missing,
   stop and ask the user for one. Do not invent data and do not generate synthetic series without
   the user's explicit agreement.
2. A good candidate is the Kaggle "Pharma sales data" set by Milan Zdravković: about six years of
   pharmacy sales for 8 drug groups, with daily, weekly and monthly files. The user must download it.
3. Decide with the user how the new data maps onto the system: either load it into `Medicines` and
   `Demand_History` (weekly or monthly), or keep it as a separate training set. Table and column
   names must not change without asking. `1_Database/01` drops the database, so any new data load
   needs its own script.

## Models to add
- 1D-CNN on a sliding window of past demand.
- LSTM (or GRU) on the same windows.
- Optional if time allows: CNN-LSTM hybrid.
Keep Naive, Moving Average and XGBoost in the comparison. They are the baselines the thesis cites.

Use PyTorch, CPU only. The target machine is a Windows laptop with no GPU, started through
`2_Website/run.bat`, which installs `requirements.txt` into `.venv`. Keep the install working there.
Fix every random seed so two runs give the same numbers.

## Evaluation
- Same data, same folds, same metrics for every model: MAE, RMSE, WAPE.
- Use rolling-origin (expanding window) validation with several folds, not one split. One split was
  the weakness the supervisor's questions exposed.
- Also report bias: the share of forecasts below actual demand. Under-forecasting causes stock-outs,
  which cost a hospital more than surplus.
- Select the model with the lowest mean WAPE across folds. If a deep model does not win, report that
  plainly. Do not tune on the test folds and do not change the comparison to make a deep model win.

## Integration
- The site must keep working end to end after every commit.
- Training a deep model inside a web request may be too slow. Measure it. If "Run AI forecast" would
  take more than about 20 seconds on a laptop CPU, propose an alternative (for example, train from a
  script and let the page load the saved model) and ask before building it.
- New model names must be added wherever the names are listed: `AI_MODELS` in `ai_forecast.py` and
  the `Model IN (...)` list in `1_Database/04_ai_forecast_view.sql`. Otherwise the view ignores them.
- `/forecasts` should show every model in the comparison table, with the selected one marked.
- Update tests T18–T21 to match the new behaviour and add tests for the new models. All tests pass
  before the work is called done. The tests reset the `medstock_ai` database.

## Rules that already apply
See `.claude/CLAUDE.md`: parameterised SQL only, no MySQL password in code or commits, explain in
Arabic and keep code and comments in English, concise answers.

## Deliverables
1. Code for the new models, integrated as above.
2. Passing tests.
3. `docs/DEEP_MODELS_RESULTS.md`: the dataset used, the fold setup, a results table for all models
   (MAE, RMSE, WAPE, bias), training time on CPU, which model was selected and why. The team will
   copy this into thesis sections 5.5 and 6, so every number in it must come from an actual run.
4. Updated `README.md` and `.claude/CLAUDE.md`.

## How to work
Start by reading the code and writing a short plan in Arabic: the dataset mapping, the model
designs, the fold setup and how training fits the site. Wait for the user's approval before coding.
Work on a branch named `deep-models` and commit in small steps.
