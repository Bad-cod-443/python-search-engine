import numpy as np
import pandas as pd
from catboost import CatBoostRanker, Pool
from sklearn.metrics import ndcg_score

full_df = pd.read_parquet("prepared_data.parquet")
cand_df = pd.read_parquet("candidates.parquet")

# Подтягиваем фичи пользователей и фильмов из витрины PySpark
movie_feats = full_df[["movieId", "movie_avg_rating", "movie_rating_count"]].drop_duplicates("movieId")
user_feats = full_df[["userId", "user_avg_rating", "user_rating_count"]].drop_duplicates("userId")
positives = full_df[full_df["label"] == 1][["userId", "movieId"]].drop_duplicates()
positives["target"] = 1

data = (
    cand_df
    .merge(movie_feats, on="movieId", how="left")
    .merge(user_feats, on="userId", how="left")
    .merge(positives, on=["userId", "movieId"], how="left")
)
data["target"] = data["target"].fillna(0).astype(int)
data = data.fillna(0)

# Делим по пользователям (70/30) и сортируем по userId (требование CatBoostRanker)
users = data["userId"].unique()
split_idx = int(len(users) * 0.7)
train_users, val_users = set(users[:split_idx]), set(users[split_idx:])

train_df = data[data["userId"].isin(train_users)].sort_values("userId").reset_index(drop=True)
val_df = data[data["userId"].isin(val_users)].sort_values("userId").reset_index(drop=True)

features = [
    "two_tower_score",
    "movie_avg_rating",
    "movie_rating_count",
    "user_avg_rating",
    "user_rating_count",
]

train_pool = Pool(data=train_df[features], label=train_df["target"], group_id=train_df["userId"])
val_pool = Pool(data=val_df[features], label=val_df["target"], group_id=val_df["userId"])

ranker = CatBoostRanker(
    iterations=300,
    learning_rate=0.05,
    depth=6,
    loss_function="YetiRank",
    verbose=50,
    random_seed=42,
)
ranker.fit(train_pool, eval_set=val_pool)

val_df["pred"] = ranker.predict(val_pool)

ndcg_scores = []
for _, group in val_df.groupby("userId"):
    if group["target"].sum() > 0:
        ndcg_scores.append(ndcg_score([group["target"].values], [group["pred"].values], k=10))

print(f"NDCG@10: {np.mean(ndcg_scores):.4f}")

ranker.save_model("catboost_ranker.cbm")
print("Model saved to catboost_ranker.cbm")