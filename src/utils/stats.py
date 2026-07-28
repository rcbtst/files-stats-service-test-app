from collections import Counter


def calculate_digits_stats(data: str) -> dict[int, int]:
    return {int(k): v for k, v in Counter(data).items()}
