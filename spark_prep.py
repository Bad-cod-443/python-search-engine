from pyspark.sql import SparkSession, functions as F

spark = (
    SparkSession.builder
    .appName("RecSysDataPrep")
    .master("local[*]")
    .getOrCreate()
)
spark.sparkContext.setLogLevel("ERROR")

movies_df = spark.read.csv("movies.csv", header=True, inferSchema=True)
ratings_df = spark.read.csv("ratings.csv", header=True, inferSchema=True)

movie_stats = ratings_df.groupBy("movieId").agg(
    F.avg("rating").alias("movie_avg_rating"),
    F.count("rating").alias("movie_rating_count"),
)

user_stats = ratings_df.groupBy("userId").agg(
    F.avg("rating").alias("user_avg_rating"),
    F.count("rating").alias("user_rating_count"),
)

dataset = (
    ratings_df
    .join(movies_df, on="movieId", how="inner")
    .join(movie_stats, on="movieId", how="left")
    .join(user_stats, on="userId", how="left")
    .withColumn("label", F.when(F.col("rating") >= 4.0, 1).otherwise(0))
)

dataset.write.mode("overwrite").parquet("prepared_data.parquet")
print("Saved prepared_data.parquet, rows:", dataset.count())

spark.stop()