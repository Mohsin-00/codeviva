#include <iostream>
#include <string>

#include "ParkingLot.h"

const std::string FILE_NAME = "parking.txt";
const int SPACES = 60;

int menu() {
    std::cout << "\n1 Enter  2 Leave  3 List  0 End\n> ";
    int choice;
    std::cin >> choice;
    return choice;
}

int main() {
    ParkingLot lot(SPACES);
    lot.load(FILE_NAME);
    int choice;
    while ((choice = menu()) != 0) {
        std::string plate;
        if (choice == 1) {
            char kind;
            std::cout << "c for car, b for bus, m for motorbike, then the number plate: ";
            std::cin >> kind >> plate;
            std::cout << (lot.enter(plate, kind) ? "Welcome\n" : "No space\n");
        } else if (choice == 2) {
            std::cout << "Number plate: ";
            std::cin >> plate;
            double price = lot.leave(plate);
            if (price < 0) {
                std::cout << "Not found\n";
            } else {
                std::cout << "Rs " << price << "\n";
            }
        } else if (choice == 3) {
            lot.print();
        }
    }
    lot.save(FILE_NAME);
    return 0;
}
