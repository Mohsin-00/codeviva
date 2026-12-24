package library;

import jakarta.persistence.Entity;
import jakarta.persistence.Id;

@Entity
public class Member {
    @Id
    private String cardNumber;
    private String name;
    private double debt;

    protected Member() {
    }

    public Member(String cardNumber, String name) {
        this.cardNumber = cardNumber;
        this.name = name;
    }

    public void addDebt(double amount) {
        debt += amount;
    }

    public void pay(double amount) {
        if (amount > debt) {
            throw new IllegalArgumentException("That is more than " + name + " owes");
        }
        debt -= amount;
    }

    public String getCardNumber() {
        return cardNumber;
    }

    public String getName() {
        return name;
    }

    public double getDebt() {
        return debt;
    }
}
