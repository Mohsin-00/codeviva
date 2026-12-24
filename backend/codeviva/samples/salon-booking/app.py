from accounts import create_customer, find_customer, password_is_right
from flask import Flask, flash, redirect, render_template, request, session, url_for
from prices import total_price
from reservations import barber_day, drop_reservation, open_times, reserve_time

app = Flask(__name__)
app.secret_key = "salon-dev-key-77"


def current_customer():
    if "customer_id" not in session:
        return None
    return find_customer(session["customer_id"])


@app.route("/")
def home():
    return render_template("home.html", customer=current_customer())


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        form = request.form
        if len(form["password"]) < 8:
            flash("The password needs at least 8 characters")
            return redirect(url_for("register"))
        session["customer_id"] = create_customer(form["name"], form["phone"], form["password"])
        return redirect(url_for("home"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        customer = password_is_right(request.form["phone"], request.form["password"])
        if customer:
            session["customer_id"] = customer["id"]
            return redirect(url_for("home"))
        flash("Wrong phone number or password")
    return render_template("login.html")


@app.route("/times/<int:barber_id>")
def times(barber_id):
    return {"times": open_times(barber_id, request.args.get("date"))}


@app.route("/reserve", methods=["POST"])
def reserve():
    customer = current_customer()
    if customer is None:
        return redirect(url_for("login"))
    result = reserve_time(customer["id"], request.form["time_id"])
    if "error" in result:
        flash(result["error"])
        return redirect(url_for("home"))
    price = total_price(request.form.getlist("service"), customer["visits"])
    return render_template("done.html", result=result, price=price)


@app.route("/reservations/<int:reservation_id>/drop", methods=["POST"])
def drop(reservation_id):
    customer = current_customer()
    if customer is None:
        return redirect(url_for("login"))
    flash("Dropped" if "cancelled" in drop_reservation(customer["id"], reservation_id) else "Not found")
    return redirect(url_for("home"))


@app.route("/barbers/<int:barber_id>/today")
def today(barber_id):
    return render_template("today.html", rows=barber_day(barber_id, request.args.get("date")))


if __name__ == "__main__":
    app.run(debug=True, port=5001)
