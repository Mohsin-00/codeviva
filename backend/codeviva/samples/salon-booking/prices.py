PRICES = {
    "haircut": 1200,
    "beard": 600,
    "colour": 3500,
    "wash": 300,
}
DISCOUNT_AFTER_VISITS = 5
DISCOUNT = 0.1


def total_price(services, visits):
    total = 0
    for service in services:
        total += PRICES.get(service, 0)
    if "haircut" in services and "beard" in services:
        total -= 200
    if visits >= DISCOUNT_AFTER_VISITS:
        total = total - total * DISCOUNT
    return round(total)


def cheapest_way(services, visits, packages=[]):
    packages.append(services)
    best = None
    for package in packages:
        price = total_price(package, visits)
        if best is None or price < best:
            best = price
    return best
