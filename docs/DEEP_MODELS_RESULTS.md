# Deep models vs XGBoost: results

Run on 6 Dec 2026 on the team laptop (Windows 11, AMD Ryzen 9 8945HS, PyTorch 2.15 CPU) with
`python 4_AI_Model/benchmark_deep.py`, fixed seeds. These are the numbers to quote.
A first run on 16 Nov on a Linux machine gave the same baseline numbers and slightly different
XGBoost and deep-model numbers (up to 0.7 WAPE points); the conclusions were the same.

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
groups (ATC codes M01AB, M01AE, N02BA, N02BE, N05B, N05C, R03, R06). Files in `data/pharma_sales/`;
on 6 Dec 2026 they were checked byte for byte (MD5) against a fresh download from Kaggle and match.
License: CC BY-NC 4.0 (cite the author).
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
| Moving Average | 14.00 | 28.18 | 25.42% | 46.4% | +0.6% | 7/13 | – |
| XGBoost | 13.55 | 26.21 | 24.61% | 44.5% | +2.4% | – | 30 s |
| **CNN** | **12.50** | **24.88** | **22.69%** | 53.0% | −4.2% | 9/13 | 42 s |
| LSTM | 12.62 | 25.12 | 22.92% | 50.9% | −2.5% | 8/13 | 120 s |
| CNN-LSTM | 12.64 | 25.27 | 22.95% | 53.1% | −3.9% | 8/13 | 122 s |

## Results: monthly data (69 months, 8 folds, 3 months ahead, 192 test points)
| Model | MAE | RMSE | WAPE | Under-forecast | Bias | Folds better than XGBoost | Training time |
|---|---|---|---|---|---|---|---|
| Naive | 52.55 | 100.19 | 22.23% | 53.6% | −1.5% | 4/8 | – |
| Seasonal Naive | 54.95 | 111.93 | 23.24% | 58.3% | −6.9% | 3/8 | – |
| Moving Average | 64.90 | 133.98 | 27.45% | 45.8% | −1.2% | 2/8 | – |
| XGBoost | 47.08 | 94.88 | 19.91% | 49.0% | −6.2% | – | 11 s |
| **CNN** | **41.77** | **81.52** | **17.67%** | 50.7% | −3.9% | 6/8 | 5 s |
| LSTM | 42.32 | 84.19 | 17.90% | 54.2% | −6.0% | 7/8 | 8 s |
| CNN-LSTM | 44.41 | 88.68 | 18.79% | 55.6% | −6.8% | 6/8 | 12 s |

Training time is the total over all folds on one CPU core (deep models: per seed). Under-forecast is
the share of forecasts below real demand. Bias is total forecast minus total demand. The whole
benchmark took about 16 minutes on the laptop.

## Results: the system's own data (20 medicines, 12 months, test = last 3 months)
Same code as the "Run AI forecast" button, run twice on 6 Dec 2026 on the laptop; both runs gave
identical numbers. Training all six models takes about 5–6 seconds.
| Model | MAE | RMSE | WAPE |
|---|---|---|---|
| Naive | 26.3 | 31.0 | 5.32% |
| Moving Average | 27.2 | 38.1 | 5.50% |
| **XGBoost** | **14.5** | **22.1** | **2.93%** |
| CNN | 19.2 | 28.2 | 3.89% |
| LSTM | 23.1 | 30.5 | 4.68% |
| CNN-LSTM | 24.5 | 30.5 | 4.96% |

## Results: the site after loading the Kaggle data (8 groups, 69 months, test = last 3 months)
Since 6 Dec 2026 the site's database holds the Kaggle monthly data (`2_Website/load_kaggle.py`).
Same code as the "Run AI forecast" button, run on the laptop: training all six models takes about
12–13 seconds, and the site selects CNN automatically because it has the lowest WAPE.
| Model | MAE | RMSE | WAPE |
|---|---|---|---|
| **CNN** | **37.4** | **68.7** | **18.89%** |
| LSTM | 38.2 | 69.0 | 19.27% |
| CNN-LSTM | 39.5 | 68.4 | 19.93% |
| Naive | 41.5 | 83.8 | 20.93% |
| Moving Average | 42.3 | 84.8 | 21.35% |
| XGBoost | 47.5 | 81.5 | 23.95% |

This is one test split (the last 3 months), so it is weaker evidence than the rolling-origin
benchmark above; the two agree that the deep models beat XGBoost on this data.
Data preparation for the site: the partial Oct 2019 month is dropped, Jan 2017 is filled, values are
rounded to whole units, dates are moved forward 7 years (a whole number of years, so each sale keeps
its real calendar month), and stock levels are set by a rule (minimum = mean demand of the last 3
months, current = 2.5 × minimum) because the source has no stock data. With 2 × minimum all 8 groups
were flagged "Forecast shortage", because the last 3 months are summer and CNN forecasts the autumn
rise in demand; 2.5 × gives a realistic mix (2 of 8 flagged with the 6 Dec forecasts).

## What the results say
1. On the larger real dataset all three deep models are more accurate than XGBoost, weekly and
   monthly. The best one (CNN in both) lowers WAPE from 24.61% to 22.69% (weekly) and from 19.91% to
   17.67% (monthly).
2. The gain is consistent but moderate: the deep models beat XGBoost in 8–9 of 13 weekly folds and
   6–7 of 8 monthly folds, not in every fold. The three deep models are close to each other, and the
   difference between them is about the size of the seed-to-seed variation (0.1–1.3 WAPE points).
   Which deep model comes first can change between runs and machines (the 16 Nov run had CNN-LSTM
   first on weekly data), so the thesis should not claim one of the three is clearly the best.
3. On the original 240 demo records XGBoost was the best, because the deep models had too few
   examples there (60 training windows). The website always chooses the model with the lowest
   WAPE; after the Kaggle data was loaded into the site, that is CNN.
4. The deep models forecast slightly low (bias −2.5% to −6.8%, and 51–56% of their forecasts are
   below real demand, against 45–49% for XGBoost). For a hospital, forecasting low is the risky
   side, so a safety margin on the suggested order is still needed.
5. On the system's own data the comparison is weak evidence either way: one test split of 3 months,
   60 training windows for the deep models (too few for early stopping), and 20 series that are
   scaled copies of one shape.

## Limits
- One pharmacy and 8 drug groups, not individual medicines. Errors are high for every model
  (17–28% WAPE) because real pharmacy demand is noisy.
- The network sizes were chosen once and not tuned. Tuning could change the order of the three
  deep models.
- The benchmark data is a different source from the system's data, so it shows what the models can
  do with enough history, not how they perform on this hospital.
