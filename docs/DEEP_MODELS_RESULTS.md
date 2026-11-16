# Deep models vs XGBoost: results

Run on 16 Nov 2026 with `python 4_AI_Model/benchmark_deep.py` (PyTorch, CPU only, fixed seeds).
Running it again gives the same numbers.

## Why this was done
The supervisor asked for deeper models than XGBoost (for example CNN). The system's own data is
240 records (20 medicines × 12 months), which is too small to judge a deep network, so the models
were also tested on a larger real dataset.

## Models
| Model | What it is |
|---|---|
| Naive | Next value = last value |
| Seasonal Naive | Next value = same period one year earlier |
| Moving Average | Mean of the last 4 weeks / 3 months |
| XGBoost | Gradient-boosted trees, one model per step ahead |
| CNN | Two 1D convolution layers (32 filters) + dense layer |
| LSTM | One LSTM layer (48 units) |
| CNN-LSTM | One convolution layer, then an LSTM layer |

All learned models read the same input: the last 12 periods, divided by their mean, plus the
season (sin/cos). The deep models were trained with Adam, L1 loss and early stopping on the most
recent 15% of the training windows. Hyperparameters were fixed before the run and not tuned on the
test folds.

## Dataset
Kaggle "Pharma sales data" (M. Zdravković): sales of one pharmacy, Jan 2014 – Oct 2019, 8 drug
groups (ATC codes M01AB, M01AE, N02BA, N02BE, N05B, N05C, R03, R06). Files in `data/pharma_sales/`.
The last, incomplete period was dropped. January 2017 is missing in the monthly file (all zeros)
and was filled with the mean of the months before and after.

## Method
Rolling-origin validation. At each fold every model is retrained on the data before the origin and
tested on the periods after it. Metrics are computed over all folds and groups together.
Deep-model numbers are the average of 3 training runs (seeds 42, 43, 44).

## Results: weekly data (301 weeks, 13 folds, 4 weeks ahead, 416 test points)
| Model | MAE | RMSE | WAPE | Under-forecast | Bias | Folds better than XGBoost | Training time |
|---|---|---|---|---|---|---|---|
| Naive | 15.45 | 30.90 | 28.06% | 50.5% | +0.1% | 4/13 | – |
| Seasonal Naive | 14.77 | 25.32 | 26.82% | 53.8% | −4.2% | 4/13 | – |
| Moving Average | 14.00 | 28.18 | 25.42% | 46.4% | +0.6% | 6/13 | – |
| XGBoost | 13.47 | 26.03 | 24.47% | 45.2% | +2.1% | – | 6 s |
| CNN | 12.65 | 25.22 | 22.97% | 53.0% | −3.9% | 8/13 | 27 s |
| LSTM | 12.64 | 25.32 | 22.95% | 50.8% | −2.4% | 8/13 | 67 s |
| **CNN-LSTM** | **12.56** | **25.07** | **22.81%** | 52.5% | −4.0% | 8/13 | 69 s |

## Results: monthly data (69 months, 8 folds, 3 months ahead, 192 test points)
| Model | MAE | RMSE | WAPE | Under-forecast | Bias | Folds better than XGBoost | Training time |
|---|---|---|---|---|---|---|---|
| Naive | 52.55 | 100.19 | 22.23% | 53.6% | −1.5% | 4/8 | – |
| Seasonal Naive | 54.95 | 111.93 | 23.24% | 58.3% | −6.9% | 3/8 | – |
| Moving Average | 64.90 | 133.98 | 27.45% | 45.8% | −1.2% | 2/8 | – |
| XGBoost | 46.95 | 95.30 | 19.86% | 48.4% | −6.0% | – | 2 s |
| **CNN** | **40.97** | **80.39** | **17.33%** | 48.9% | −4.4% | 6/8 | 3 s |
| LSTM | 42.04 | 83.75 | 17.79% | 54.5% | −6.3% | 7/8 | 5 s |
| CNN-LSTM | 43.16 | 85.98 | 18.26% | 55.4% | −6.0% | 6/8 | 6 s |

Training time is the total over all folds on one CPU core. Under-forecast is the share of forecasts
below real demand. Bias is total forecast minus total demand.

## Results: the system's own data (20 medicines, 12 months, test = last 3 months)
| Model | MAE | RMSE | WAPE |
|---|---|---|---|
| Naive | 26.3 | 31.0 | 5.32% |
| Moving Average | 27.2 | 38.1 | 5.50% |
| **XGBoost** | **14.5** | **22.0** | **2.93%** |
| CNN | 19.2 | 28.2 | 3.89% |
| LSTM | 23.1 | 30.5 | 4.68% |
| CNN-LSTM | 24.5 | 30.5 | 4.96% |

## What the results say
1. On the larger real dataset all three deep models are more accurate than XGBoost, weekly and
   monthly. The best one lowers WAPE from 24.47% to 22.81% (weekly) and from 19.86% to 17.33% (monthly).
2. The gain is consistent but moderate: the deep models beat XGBoost in 8 of 13 weekly folds and
   6–7 of 8 monthly folds, not in every fold. The three deep models are close to each other, and the
   difference between them is about the size of the run-to-run variation (0.1–0.8 WAPE points).
3. On the system's own 240 records XGBoost stays the best. The deep models have too few examples
   there (60 training windows). The website therefore keeps choosing the model with the lowest
   WAPE automatically, and today that is XGBoost.
4. The deep models forecast slightly low (bias −2% to −6%). For a hospital, forecasting low is the
   risky side, so a safety margin on the suggested order is still needed.

## Limits
- One pharmacy and 8 drug groups, not individual medicines. Errors are high for every model
  (17–28% WAPE) because real pharmacy demand is noisy.
- The network sizes were chosen once and not tuned. Tuning could change the order of the three
  deep models.
- The benchmark data is a different source from the system's data, so it shows what the models can
  do with enough history, not how they perform on this hospital.
