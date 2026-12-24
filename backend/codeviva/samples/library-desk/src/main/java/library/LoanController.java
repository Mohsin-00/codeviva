package library;

import java.util.List;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/loans")
public class LoanController {
    private final LoanService service;

    public LoanController(LoanService service) {
        this.service = service;
    }

    @PostMapping
    public ResponseEntity<Loan> lend(@RequestBody LoanRequest request) {
        Loan loan = service.lend(request.bookId(), request.cardNumber());
        return ResponseEntity.status(HttpStatus.CREATED).body(loan);
    }

    @PostMapping("/{id}/return")
    public Map<String, Double> giveBack(@PathVariable Long id) {
        return Map.of("fine", service.takeBack(id));
    }

    @GetMapping("/member/{cardNumber}")
    public List<Loan> ofMember(@PathVariable String cardNumber) {
        return service.openLoans(cardNumber);
    }

    @GetMapping("/overdue")
    public Map<String, List<String>> overdue() {
        return service.overdueByMember();
    }

    @ExceptionHandler(NotFoundException.class)
    public ResponseEntity<String> notFound(NotFoundException problem) {
        return ResponseEntity.status(HttpStatus.NOT_FOUND).body(problem.getMessage());
    }

    @ExceptionHandler(RefusedException.class)
    public ResponseEntity<String> refused(RefusedException problem) {
        return ResponseEntity.status(HttpStatus.CONFLICT).body(problem.getMessage());
    }
}
