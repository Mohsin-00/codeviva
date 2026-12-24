#include "Vehicle.h"

#include <cmath>

const int FREE_MINUTES = 15;
const double DAY_LIMIT = 600;

Vehicle::Vehicle(const std::string& plate, std::time_t cameAt) : plate_(plate), cameAt_(cameAt) {}

double Vehicle::toPay(std::time_t now) const {
    double minutes = std::difftime(now, cameAt_) / 60;
    if (minutes <= FREE_MINUTES) {
        return 0;
    }
    double price = std::ceil(minutes / 60) * pricePerHour();
    return price > DAY_LIMIT ? DAY_LIMIT : price;
}
