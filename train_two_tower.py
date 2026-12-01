import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

df = pd.read_parquet("prepared_data.parquet")

# Per-user time-based split (80/20), чтобы не было утечки будущего
df = df.sort_values(["userId", "timestamp"]).reset_index(drop=True)
df["rank"] = df.groupby("userId").cumcount()
df["cnt"] = df.groupby("userId")["movieId"].transform("count")

train_df = df[df["rank"] < df["cnt"] * 0.8].copy()
test_df = df[df["rank"] >= df["cnt"] * 0.8].copy()

user2idx = {u: i for i, u in enumerate(train_df["userId"].unique())}
item2idx = {m: i for i, m in enumerate(train_df["movieId"].unique())}
idx2item = {i: m for m, i in item2idx.items()}

train_df["u_idx"] = train_df["userId"].map(user2idx)
train_df["i_idx"] = train_df["movieId"].map(item2idx)

test_df = test_df[test_df["userId"].isin(user2idx) & test_df["movieId"].isin(item2idx)].copy()
test_df["u_idx"] = test_df["userId"].map(user2idx)
test_df["i_idx"] = test_df["movieId"].map(item2idx)


class TwoTowerModel(nn.Module):
    def __init__(self, num_users, num_items, emb_dim=32):
        super().__init__()
        self.user_emb = nn.Embedding(num_users, emb_dim)
        self.item_emb = nn.Embedding(num_items, emb_dim)
        self.user_mlp = nn.Sequential(nn.Linear(emb_dim, emb_dim), nn.ReLU(), nn.Linear(emb_dim, emb_dim))
        self.item_mlp = nn.Sequential(nn.Linear(emb_dim, emb_dim), nn.ReLU(), nn.Linear(emb_dim, emb_dim))

    def get_user_vec(self, u):
        return self.user_mlp(self.user_emb(u))

    def get_item_vec(self, i):
        return self.item_mlp(self.item_emb(i))

    def forward(self, u, i):
        return (self.get_user_vec(u) * self.get_item_vec(i)).sum(dim=1)


device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
model = TwoTowerModel(len(user2idx), len(item2idx)).to(device)
optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
criterion = nn.BCEWithLogitsLoss()

train_ds = TensorDataset(
    torch.tensor(train_df["u_idx"].values, dtype=torch.long),
    torch.tensor(train_df["i_idx"].values, dtype=torch.long),
    torch.tensor(train_df["label"].values, dtype=torch.float32),
)
loader = DataLoader(train_ds, batch_size=512, shuffle=True)

for epoch in range(5):
    model.train()
    total_loss = 0.0
    for u, i, y in loader:
        u, i, y = u.to(device), i.to(device), y.to(device)
        optimizer.zero_grad()
        loss = criterion(model(u, i), y)
        loss.backward()
        optimizer.step()
        total_loss += loss.item()
    print(f"Epoch {epoch + 1}/5 | Loss: {total_loss / len(loader):.4f}")

# Считаем Recall@100 и сохраняем топ-100 кандидатов для CatBoost
model.eval()
with torch.no_grad():
    all_items = torch.arange(len(item2idx), device=device)
    item_vecs = model.get_item_vec(all_items)

    recalls = []
    candidates_rows = []
    test_pos = test_df[test_df["label"] == 1].groupby("u_idx")["i_idx"].apply(set).to_dict()

    for u_idx, true_items in test_pos.items():
        u_vec = model.get_user_vec(torch.tensor([u_idx], device=device))
        scores = torch.matmul(item_vecs, u_vec.squeeze(0))
        top_scores, top_indices = torch.topk(scores, 100)

        top_100 = set(top_indices.cpu().numpy())
        recalls.append(len(top_100 & true_items) / len(true_items))

        user_id = int(test_df[test_df["u_idx"] == u_idx]["userId"].iloc[0])
        for score, i_idx in zip(top_scores.cpu().numpy(), top_indices.cpu().numpy()):
            candidates_rows.append((user_id, int(idx2item[i_idx]), float(score)))

print(f"Recall@100: {np.mean(recalls):.4f}")

cand_df = pd.DataFrame(candidates_rows, columns=["userId", "movieId", "two_tower_score"])
cand_df.to_parquet("candidates.parquet", index=False)
print("Saved candidates.parquet, rows:", len(cand_df))