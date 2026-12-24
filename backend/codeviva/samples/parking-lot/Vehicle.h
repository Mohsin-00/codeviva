#pragma once
#include <ctime>
#include <string>

class Vehicle {
public:
    Vehicle(const std::string& plate, std::time_t cameAt);
    virtual ~Vehicle() = default;

    virtual double pricePerHour() const = 0;
    virtual int spaces() const { return 1; }
    virtual std::string kind() const = 0;
    double toPay(std::time_t now) const;

    const std::string& plate() const { return plate_; }
    std::time_t cameAt() const { return cameAt_; }

private:
    std::string plate_;
    std::time_t cameAt_;
};

class Car : public Vehicle {
public:
    using Vehicle::Vehicle;
    double pricePerHour() const override { return 50; }
    std::string kind() const override { return "car"; }
};

class Bus : public Vehicle {
public:
    using Vehicle::Vehicle;
    double pricePerHour() const override { return 200; }
    int spaces() const override { return 3; }
    std::string kind() const override { return "bus"; }
};

class Motorbike : public Vehicle {
public:
    using Vehicle::Vehicle;
    double pricePerHour() const override { return 20; }
    std::string kind() const override { return "motorbike"; }
};
