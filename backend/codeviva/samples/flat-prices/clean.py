import pandas as pd

MARLA_IN_SQFT = 225
CHEAPEST = 500_000


def to_sqft(text):
    """'5 Marla' or '1,250 sqft' as a number."""
    number, unit = text.replace(",", "").split()
    if unit.lower().startswith("marla"):
        return float(number) * MARLA_IN_SQFT
    if unit.lower().startswith("kanal"):
        return float(number) * MARLA_IN_SQFT * 20
    return float(number)


def load_adverts(path):
    adverts = pd.read_csv(path)
    adverts = adverts.drop_duplicates(subset=["link"])
    adverts["sqft"] = adverts["area"].apply(to_sqft)
    adverts["baths"] = adverts["baths"].fillna(adverts["baths"].median())
    adverts = adverts[adverts["price"] > CHEAPEST]
    limit = adverts["price"].quantile(0.99)
    return adverts[adverts["price"] < limit]


def by_district(adverts):
    prices = {}
    for _, row in adverts.iterrows():
        district = row["district"]
        if district not in prices:
            prices[district] = []
        prices[district].append(row["price"] / row["sqft"])
    return {district: sum(values) / len(values) for district, values in prices.items()}
