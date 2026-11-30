"""The LSTM: reads the last WINDOW days and gives the chance the price is higher in a week."""
import numpy as np
import torch
from torch import nn

from . import config


class Net(nn.Module):
    def __init__(self, n_features, hidden=config.HIDDEN):
        super().__init__()
        self.lstm = nn.LSTM(n_features, hidden, batch_first=True)
        self.drop = nn.Dropout(0.2)
        self.head = nn.Linear(hidden, 1)

    def forward(self, x):
        out, _ = self.lstm(x)
        return self.head(self.drop(out[:, -1])).squeeze(-1)


def _batches(n, size, rng):
    order = rng.permutation(n)
    for s in range(0, n, size):
        yield order[s: s + size]


def _loss(net, X, y):
    net.eval()
    with torch.no_grad():
        logits = torch.cat([net(torch.from_numpy(X[s: s + 4096])) for s in range(0, len(X), 4096)])
        return float(nn.functional.binary_cross_entropy_with_logits(logits, torch.from_numpy(y)))


def fit(X, y, seed, X_val=None, y_val=None, epochs=None):
    """Train with early stopping on the validation set, or for a fixed number of epochs.

    Returns (net, best_epoch, history)."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    net = Net(X.shape[2])
    opt = torch.optim.Adam(net.parameters(), lr=config.LR, weight_decay=1e-5)
    lossf = nn.BCEWithLogitsLoss()
    best, best_state, best_epoch, wait, hist = np.inf, None, 0, 0, []
    max_epochs = epochs or config.MAX_EPOCHS
    for epoch in range(1, max_epochs + 1):
        net.train()
        for b in _batches(len(X), config.BATCH, rng):
            opt.zero_grad()
            loss = lossf(net(torch.from_numpy(X[b])), torch.from_numpy(y[b]))
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
        if X_val is None:
            continue
        vl = _loss(net, X_val, y_val)
        hist.append(round(vl, 5))
        if vl < best - 1e-5:
            best, best_epoch, wait = vl, epoch, 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            wait += 1
            if wait >= config.PATIENCE:
                break
    if best_state is not None:
        net.load_state_dict(best_state)
    return net, (best_epoch or max_epochs), hist


def predict(nets, X):
    """Average chance of 'up' across an ensemble of nets."""
    if len(X) == 0:
        return np.zeros(0)
    probs = []
    for net in nets:
        net.eval()
        with torch.no_grad():
            p = torch.cat([torch.sigmoid(net(torch.from_numpy(X[s: s + 4096]))) for s in range(0, len(X), 4096)])
        probs.append(p.numpy())
    return np.mean(probs, axis=0)
