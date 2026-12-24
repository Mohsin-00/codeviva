package library;

import java.time.LocalDate;
import java.time.temporal.ChronoUnit;
import org.springframework.stereotype.Component;

@Component
public class FineCalculator {
    private static final double PER_DAY = 10.0;
    private static final double AFTER_TWO_WEEKS = 25.0;
    private static final int GRACE_DAYS = 2;

    public double fineFor(LocalDate dueOn, LocalDate returnedOn) {
        long late = ChronoUnit.DAYS.between(dueOn, returnedOn);
        if (late <= GRACE_DAYS) {
            return 0;
        }
        double fine = 0;
        for (long day = 1; day <= late; day++) {
            if (day <= 14) {
                fine += PER_DAY;
            } else {
                fine += AFTER_TWO_WEEKS;
            }
        }
        return fine;
    }
}
