package library;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class LoanService {
    private static final int MAX_LOANS = 4;
    private static final int LOAN_DAYS = 21;
    private static final double MAX_DEBT = 500.0;

    private final BookRepository books;
    private final MemberRepository members;
    private final LoanRepository loans;
    private final FineCalculator fines;

    public LoanService(BookRepository books, MemberRepository members, LoanRepository loans, FineCalculator fines) {
        this.books = books;
        this.members = members;
        this.loans = loans;
        this.fines = fines;
    }

    @Transactional
    public Loan lend(Long bookId, String cardNumber) {
        Member member = findMember(cardNumber);
        Book book = books.findById(bookId).orElseThrow(() -> new NotFoundException("No book with number " + bookId));
        if (member.getDebt() > MAX_DEBT) {
            throw new RefusedException(member.getName() + " has to pay first");
        }
        if (openLoans(cardNumber).size() >= MAX_LOANS) {
            throw new RefusedException("Four books at the same time are the limit");
        }
        book.lendOne();
        books.save(book);
        return loans.save(new Loan(book, member, LocalDate.now().plusDays(LOAN_DAYS)));
    }

    @Transactional
    public double takeBack(Long loanId) {
        Loan loan = loans.findById(loanId).orElseThrow(() -> new NotFoundException("No loan with number " + loanId));
        if (!loan.isOpen()) {
            throw new RefusedException("This book is already back");
        }
        LocalDate today = LocalDate.now();
        double fine = fines.fineFor(loan.getDueOn(), today);
        loan.close(today);
        loan.getBook().takeBack();
        loan.getMember().addDebt(fine);
        loans.save(loan);
        return fine;
    }

    public List<Loan> openLoans(String cardNumber) {
        return loans.findByMemberAndReturnedOnIsNull(findMember(cardNumber));
    }

    public Map<String, List<String>> overdueByMember() {
        Map<String, List<String>> result = new HashMap<>();
        for (Member member : members.findAll()) {
            for (Loan loan : loans.findAll()) {
                if (loan.isOpen() && loan.getMember().getCardNumber().equals(member.getCardNumber())
                        && loan.getDueOn().isBefore(LocalDate.now())) {
                    result.computeIfAbsent(member.getName(), name -> new ArrayList<>()).add(loan.getBook().getTitle());
                }
            }
        }
        return result;
    }

    private Member findMember(String cardNumber) {
        return members.findById(cardNumber).orElseThrow(() -> new NotFoundException("Unknown card " + cardNumber));
    }
}
