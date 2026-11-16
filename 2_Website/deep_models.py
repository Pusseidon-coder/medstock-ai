"""MedStock AI - deep-learning forecasters (PyTorch, CPU).

Three small networks that read a window of past demand and predict the next steps:
  - CNN       : 1D convolutions over the window
  - LSTM      : recurrent network over the window
  - CNN-LSTM  : convolutions first, then an LSTM on their output

Every window is divided by its own mean, so one network fits series of any size.
Used by ai_forecast.py (the website) and 4_AI_Model/benchmark_deep.py (the benchmark).
"""
import math

import numpy as np

try:
    import torch
    from torch import nn
    AVAILABLE = True
except ImportError:  # the site still works without PyTorch, it just skips these models
    AVAILABLE = False

DEEP_MODELS = ("CNN", "LSTM", "CNN-LSTM")
SEED = 42


def window_input(series, t, lookback, season_pos, period):
    """Input for predicting position t onward from the `lookback` values before it.
    Returns (x, base): x has shape (lookback, 3) = scaled demand, sin, cos of the season."""
    w = np.asarray(series[t - lookback:t], dtype=np.float32)
    base = float(w.mean()) or 1.0
    ang = 2 * math.pi * season_pos / period
    x = np.stack([w / base,
                  np.full(lookback, math.sin(ang), dtype=np.float32),
                  np.full(lookback, math.cos(ang), dtype=np.float32)], axis=1)
    return x, base


if AVAILABLE:
    class CNN(nn.Module):
        def __init__(self, lookback, horizon, channels=3):
            super().__init__()
            self.conv = nn.Sequential(
                nn.Conv1d(channels, 32, kernel_size=3, padding=1), nn.ReLU(),
                nn.Conv1d(32, 32, kernel_size=3, padding=1), nn.ReLU())
            self.head = nn.Sequential(nn.Flatten(), nn.Linear(32 * lookback, 64), nn.ReLU(),
                                      nn.Linear(64, horizon))

        def forward(self, x):                      # x: (batch, lookback, channels)
            return self.head(self.conv(x.transpose(1, 2)))

    class LSTM(nn.Module):
        def __init__(self, lookback, horizon, channels=3):
            super().__init__()
            self.rnn = nn.LSTM(channels, 48, batch_first=True)
            self.head = nn.Linear(48, horizon)

        def forward(self, x):
            out, _ = self.rnn(x)
            return self.head(out[:, -1])

    class CNNLSTM(nn.Module):
        def __init__(self, lookback, horizon, channels=3):
            super().__init__()
            self.conv = nn.Sequential(nn.Conv1d(channels, 32, kernel_size=3, padding=1), nn.ReLU())
            self.rnn = nn.LSTM(32, 48, batch_first=True)
            self.head = nn.Linear(48, horizon)

        def forward(self, x):
            z = self.conv(x.transpose(1, 2)).transpose(1, 2)
            out, _ = self.rnn(z)
            return self.head(out[:, -1])

    _NETS = {"CNN": CNN, "LSTM": LSTM, "CNN-LSTM": CNNLSTM}


def fit(kind, X, Y, seed=SEED, epochs=300, lr=0.003, val_frac=0.15, patience=30):
    """Train one network. X: (n, lookback, 3), Y: (n, horizon) scaled by the window mean.
    The last `val_frac` of the samples (the most recent ones) are used for early stopping,
    so the test data is never seen during training."""
    torch.manual_seed(seed)
    torch.set_num_threads(1)                       # same numbers on every run
    X = torch.tensor(np.asarray(X, dtype=np.float32))
    Y = torch.tensor(np.asarray(Y, dtype=np.float32)) - 1.0   # centre the target around 0
    n_val = int(len(X) * val_frac) if len(X) >= 40 else 0
    Xtr, Ytr = (X[:-n_val], Y[:-n_val]) if n_val else (X, Y)
    net = _NETS[kind](X.shape[1], Y.shape[1], X.shape[2])
    opt = torch.optim.Adam(net.parameters(), lr=lr, weight_decay=1e-4)
    loss_fn = nn.L1Loss()
    gen = torch.Generator().manual_seed(seed)
    batch = 64 if len(Xtr) > 256 else len(Xtr)
    best, best_state, bad = float("inf"), None, 0
    for _ in range(epochs):
        net.train()
        order = torch.randperm(len(Xtr), generator=gen)
        for i in range(0, len(Xtr), batch):
            idx = order[i:i + batch]
            opt.zero_grad()
            loss_fn(net(Xtr[idx]), Ytr[idx]).backward()
            opt.step()
        if n_val:
            net.eval()
            with torch.no_grad():
                v = float(loss_fn(net(X[-n_val:]), Y[-n_val:]))
            if v < best - 1e-5:
                best, bad = v, 0
                best_state = {k: p.clone() for k, p in net.state_dict().items()}
            else:
                bad += 1
                if bad >= patience:
                    break
    if best_state:
        net.load_state_dict(best_state)
    net.eval()
    return net


def predict(net, X):
    """Returns scaled predictions, shape (n, horizon). Multiply by the window mean."""
    with torch.no_grad():
        out = net(torch.tensor(np.asarray(X, dtype=np.float32))).numpy() + 1.0
    return np.maximum(out, 0.0)
