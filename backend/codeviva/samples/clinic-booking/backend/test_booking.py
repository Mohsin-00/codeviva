import booking


def test_a_taken_slot_cannot_be_booked_again(database):
    booking.book_slot(patient_id=1, slot_id=7)
    result = booking.book_slot(patient_id=2, slot_id=7)
    assert result == {"error": "Somebody else has just taken this slot"}
