import joblib
import pandas as pd
from flask import Flask, render_template, request

app = Flask(__name__)
saved = joblib.load("model.joblib")


def predict_price(form):
    row = pd.DataFrame(
        [
            {
                "sqft": float(form["sqft"]),
                "beds": int(form["beds"]),
                "baths": int(form["baths"]),
                "district": form["district"],
                "purpose": "For Sale",
            }
        ]
    )
    return saved["model"].predict(saved["columns"].transform(row))[0]


@app.route("/", methods=["GET", "POST"])
def index():
    price = None
    if request.method == "POST":
        try:
            price = round(predict_price(request.form), -4)
        except Exception as error:
            print(error)
    return render_template("index.html", price=price)


if __name__ == "__main__":
    app.run(debug=True)
