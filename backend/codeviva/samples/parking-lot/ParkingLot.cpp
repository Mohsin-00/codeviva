#include "ParkingLot.h"

#include <algorithm>
#include <fstream>
#include <iomanip>
#include <iostream>

ParkingLot::ParkingLot(int spaces) : spaces_(spaces) {}

ParkingLot::~ParkingLot() {
    for (Vehicle* vehicle : inside_) {
        delete vehicle;
    }
}

Vehicle* makeVehicle(char kind, const std::string& plate, std::time_t cameAt) {
    switch (kind) {
        case 'c':
            return new Car(plate, cameAt);
        case 'b':
            return new Bus(plate, cameAt);
        case 'm':
            return new Motorbike(plate, cameAt);
        default:
            return nullptr;
    }
}

int ParkingLot::freeSpaces() const {
    int used = 0;
    for (const Vehicle* vehicle : inside_) {
        used += vehicle->spaces();
    }
    return spaces_ - used;
}

Vehicle* ParkingLot::find(const std::string& plate) const {
    for (Vehicle* vehicle : inside_) {
        if (vehicle->plate() == plate) {
            return vehicle;
        }
    }
    return nullptr;
}

bool ParkingLot::enter(const std::string& plate, char kind) {
    if (find(plate) != nullptr) {
        std::cout << plate << " is already inside\n";
        return false;
    }
    Vehicle* vehicle = makeVehicle(kind, plate, std::time(nullptr));
    if (vehicle == nullptr || vehicle->spaces() > freeSpaces()) {
        return false;
    }
    inside_.push_back(vehicle);
    return true;
}

double ParkingLot::leave(const std::string& plate) {
    Vehicle* vehicle = find(plate);
    if (vehicle == nullptr) {
        return -1;
    }
    double price = vehicle->toPay(std::time(nullptr));
    earned_ += price;
    inside_.erase(std::remove(inside_.begin(), inside_.end(), vehicle), inside_.end());
    return price;
}

void ParkingLot::print() const {
    std::cout << freeSpaces() << " of " << spaces_ << " spaces are free\n";
    for (size_t i = 0; i < inside_.size(); i++) {
        std::cout << std::setw(3) << i + 1 << "  " << std::setw(10) << inside_[i]->plate() << "  "
                  << inside_[i]->kind() << "\n";
    }
}

void ParkingLot::save(const std::string& file) const {
    std::ofstream out(file);
    out << earned_ << "\n";
    for (const Vehicle* vehicle : inside_) {
        out << vehicle->kind()[0] << " " << vehicle->plate() << " " << vehicle->cameAt() << "\n";
    }
}

void ParkingLot::load(const std::string& file) {
    std::ifstream in(file);
    in >> earned_;
    char kind;
    std::string plate;
    std::time_t cameAt;
    while (in >> kind >> plate >> cameAt) {
        inside_.push_back(makeVehicle(kind, plate, cameAt));
    }
}
