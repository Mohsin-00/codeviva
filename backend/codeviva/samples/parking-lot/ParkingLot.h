#pragma once
#include <map>
#include <string>
#include <vector>

#include "Vehicle.h"

class ParkingLot {
public:
    explicit ParkingLot(int spaces);
    ~ParkingLot();

    bool enter(const std::string& plate, char kind);
    double leave(const std::string& plate);
    int freeSpaces() const;
    void print() const;
    void save(const std::string& file) const;
    void load(const std::string& file);

private:
    Vehicle* find(const std::string& plate) const;

    int spaces_;
    double earned_ = 0;
    std::vector<Vehicle*> inside_;
};

Vehicle* makeVehicle(char kind, const std::string& plate, std::time_t cameAt);
