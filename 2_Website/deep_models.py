"""MedStock AI - deep learning forecasters (1D-CNN and LSTM) built with PyTorch.

Both networks are trained the same way as the XGBoost model in ai_forecast.py so the
comparison is fair:
  - pooled: one network learns from every medicine at once
  - input : the last WINDOW months of a medicine, divided by the most recent month
            (so values are ~1 for every medicine), plus month-of-year as sin/cos
  - target: growth of next month vs last month
  - multi-step forecasts are recursive (each prediction becomes the next input)
Because the dataset is small, each model is an ensemble of a few seeds with weight decay
and early-stopped training length, which keeps the variance down.

If PyTorch is not installed, AVAILABLE is False and ai_forecast.py simply skips these models.
"""
import math

import numpy as np

try:
    import torch
    from torch import nn
    AVAILABLE = True
except ImportError:  # the site keeps working with XGBoost only
    AVAILABLE = False

WINDOW = 3      # months of history fed to the network
SEEDS = 5       # ensemble size
EPOCHS = 400
LR = 0.01
WEIGHT_DECAY = 1e-3


def _month_enc(month):
    return math.sin(2 * math.pi * month / 12), math.cos(2 * math.pi * month / 12)


def _sample(series, t, months_of):
    """Input for predicting position t: (WINDOW, 3) sequence + target-month encoding."""
    base = series[t - 1] or 1e-6
    seq = []
    for k in range(t - WINDOW, t):
        s, c = _month_enc(months_of(k))
        seq.append([series[k] / base, s, c])
    return seq, list(_month_enc(months_of(t)))


if AVAILABLE:
    class CNN1D(nn.Module):
        """Two 1D convolutions over the time axis, global average pooling, dense head."""

        def __init__(self, ch=16):
            super().__init__()
            self.conv = nn.Sequential(
                nn.Conv1d(3, ch, kernel_size=2, padding=1), nn.ReLU(),
                nn.Conv1d(ch, ch, kernel_size=2), nn.ReLU(),
                nn.AdaptiveAvgPool1d(1))
            self.head = nn.Sequential(nn.Linear(ch + 2, 16), nn.ReLU(), nn.Linear(16, 1))

        def forward(self, seq, month):
            h = self.conv(seq.transpose(1, 2)).flatten(1)  # (batch, channels*time)
            return self.head(torch.cat([h, month], 1)).squeeze(1)

    class LSTMNet(nn.Module):
        """Single-layer LSTM; the last hidden state goes to a dense head."""

        def __init__(self, hidden=16):
            super().__init__()
            self.lstm = nn.LSTM(3, hidden, batch_first=True)
            self.head = nn.Sequential(nn.Linear(hidden + 2, 16), nn.ReLU(), nn.Linear(16, 1))

        def forward(self, seq, month):
            _, (h, _) = self.lstm(seq)
            return self.head(torch.cat([h[-1], month], 1)).squeeze(1)

    ARCHS = {"1D-CNN": CNN1D, "LSTM": LSTMNet}


class DeepForecaster:
    """Ensemble of one architecture ("1D-CNN" or "LSTM"), same interface for both."""

    def __init__(self, name):
        self.name = name
        self.nets = []

    def fit(self, series_by_med, months, upto):
        seqs, mons, ys = [], [], []
        for s in series_by_med.values():
            for t in range(WINDOW, upto):
                seq, mon = _sample(s, t, lambda k: months[k])
                seqs.append(seq)
                mons.append(mon)
                ys.append(s[t] / (s[t - 1] or 1e-6) - 1)
        X = torch.tensor(seqs, dtype=torch.float32)
        M = torch.tensor(mons, dtype=torch.float32)
        y = torch.tensor(ys, dtype=torch.float32)
        torch.set_num_threads(1)
        self.nets = []
        for seed in range(SEEDS):
            torch.manual_seed(seed)
            net = ARCHS[self.name]()
            opt = torch.optim.Adam(net.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)
            for _ in range(EPOCHS):  # full-batch: the dataset is a few hundred rows
                opt.zero_grad()
                loss = nn.functional.l1_loss(net(X, M), y)  # L1 matches the MAE/WAPE metrics
                loss.backward()
                opt.step()
            net.eval()
            self.nets.append(net)
        return self

    def predict(self, series, start_month, start_t, steps):
        """Recursive multi-step forecast, same as predict_ml in ai_forecast.py."""
        s = list(series)
        out = []
        with torch.no_grad():
            for k in range(steps):
                t = start_t + k
                month_at = lambda i: (start_month + (i - start_t) - 1) % 12 + 1
                seq, mon = _sample(s, t, month_at)
                X = torch.tensor([seq], dtype=torch.float32)
                M = torch.tensor([mon], dtype=torch.float32)
                growth = float(np.mean([net(X, M).item() for net in self.nets]))
                p = max(0.0, s[t - 1] * (1 + growth))
                s.append(p)
                out.append(p)
        return out
