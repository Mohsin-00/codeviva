import joblib
from clean import load_adverts
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import OneHotEncoder, StandardScaler

NUMBERS = ["sqft", "beds", "baths"]
WORDS = ["district", "purpose"]
GOOD_ENOUGH = 0.8


def split_data(adverts):
    features = adverts[NUMBERS + WORDS]
    target = adverts["price"]
    columns = ColumnTransformer(
        [
            ("numbers", StandardScaler(), NUMBERS),
            ("words", OneHotEncoder(handle_unknown="ignore"), WORDS),
        ]
    )
    ready = columns.fit_transform(features)
    X_train, X_test, y_train, y_test = train_test_split(ready, target, test_size=0.2, random_state=42)
    return columns, X_train, X_test, y_train, y_test


def compare_models(X_train, X_test, y_train, y_test):
    models = {
        "linear": LinearRegression(),
        "forest": RandomForestRegressor(n_estimators=200, max_depth=18, n_jobs=-1),
    }
    scores = {}
    for name, model in models.items():
        model.fit(X_train, y_train)
        guess = model.predict(X_test)
        scores[name] = r2_score(y_test, guess)
        print(name, "r2", round(scores[name], 3), "error", round(mean_absolute_error(y_test, guess)))
    best = max(scores, key=scores.get)
    if scores[best] < GOOD_ENOUGH:
        raise SystemExit(f"{best} only reaches {scores[best]:.2f}")
    return models[best]


def main():
    adverts = load_adverts("data/adverts.csv")
    columns, *parts = split_data(adverts)
    model = compare_models(*parts)
    joblib.dump({"columns": columns, "model": model}, "model.joblib")


if __name__ == "__main__":
    main()
