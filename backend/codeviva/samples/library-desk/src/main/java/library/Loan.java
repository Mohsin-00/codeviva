package library;

import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.Id;
import jakarta.persistence.ManyToOne;
import java.time.LocalDate;

@Entity
public class Loan {
    @Id
    @GeneratedValue
    private Long id;
    @ManyToOne
    private Book book;
    @ManyToOne
    private Member member;
    private LocalDate dueOn;
    private LocalDate returnedOn;

    protected Loan() {
    }

    public Loan(Book book, Member member, LocalDate dueOn) {
        this.book = book;
        this.member = member;
        this.dueOn = dueOn;
    }

    public void close(LocalDate day) {
        returnedOn = day;
    }

    public boolean isOpen() {
        return returnedOn == null;
    }

    public Book getBook() {
        return book;
    }

    public Member getMember() {
        return member;
    }

    public LocalDate getDueOn() {
        return dueOn;
    }
}
