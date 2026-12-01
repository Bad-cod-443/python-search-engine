import pandas as pd
from catboost import CatBoostRanker
from fastapi import FastAPI, HTTPException

app = FastAPI(title="Two-Stage RecSys API")

ranker = CatBoostRanker()
ranker.load_model("catboost_ranker.cbm")

full_df = pd.read_parquet("prepared_data.parquet")
cand_df = pd.read_parquet("candidates.parquet")

movie_feats = full_df[["movieId", "title", "movie_avg_rating", "movie_rating_count"]].drop_duplicates("movieId")
user_feats = full_df[["userId", "user_avg_rating", "user_rating_count"]].drop_duplicates("userId")

FEATURES = [
    "two_tower_score",
    "movie_avg_rating",
    "movie_rating_count",
    "user_avg_rating",
    "user_rating_count",
]


@app.get("/recommend/{user_id}")
def recommend(user_id: int, top_k: int = 10):
    user_cands = cand_df[cand_df["userId"] == user_id].copy()
    if user_cands.empty:
        raise HTTPException(status_code=404, detail="User not found")

    df = (
        user_cands
        .merge(movie_feats, on="movieId", how="left")
        .merge(user_feats, on="userId", how="left")
        .fillna(0)
    )
    df["score"] = ranker.predict(df[FEATURES])
    top = df.sort_values("score", ascending=False).head(top_k)

    return {
        "user_id": user_id,
        "recommendations": top[["movieId", "title", "score"]].to_dict(orient="records"),
    }
