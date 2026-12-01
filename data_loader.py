import csv
from typing import Generator
from models import Movie  


def load_movies(filepath: str) -> Generator[Movie, None, None]:
    """
    Генератор, который читает CSV-файл построчно и возвращает объекты Movie.
    """
    with open(filepath, mode='r', encoding='utf-8') as file:
        reader = csv.DictReader(file)

        for row in reader:
            # Превращаем строку 'Action|Comedy' в список ['Action', 'Comedy']
            genres = row['genres'].split('|')

            # Для простоты пока ставим рейтинг 0.0, если его нет в этом файле
            movie = Movie(
                movie_id=int(row['movieId']),
                title=row['title'],
                genres=genres,
                rating=0.0
            )

            yield movie


# --- Проверка работы генератора ---
if __name__ == "__main__":
    

   
    generator = load_movies("movies.csv")

    print("Первый фильм:", next(generator))
    print("Второй фильм:", next(generator))
    print("Третий фильм:", next(generator))
