package library;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.time.LocalDate;
import org.junit.jupiter.api.Test;

class FineCalculatorTest {
    private final FineCalculator fines = new FineCalculator();
    private final LocalDate due = LocalDate.of(2026, 11, 2);

    @Test
    void twoDaysLateCostsNothing() {
        assertEquals(0, fines.fineFor(due, due.plusDays(2)));
    }

    @Test
    void afterTwoWeeksItGetsMoreExpensive() {
        assertEquals(14 * 10 + 25, fines.fineFor(due, due.plusDays(15)));
    }
}
