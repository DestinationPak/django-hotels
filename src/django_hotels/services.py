"""Business rules for hotel bookings, independent of any API layer."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F

from django_hotels.choices import HotelBookingStatus
from django_hotels.models import HotelAvailability, HotelBooking

NOT_OPEN = "This date is not open for booking."
SOLD_OUT = "No rooms left on this date."
ALREADY_CANCELLED = "Booking is already cancelled."
CANNOT_BE_CANCELLED = "Booking cannot be cancelled."


def create_hotel_booking(  # pylint:disable=too-many-arguments
    availability,
    *,
    full_name,
    email,
    phone_number,
    guests=1,
    message=None,
    created_by=None,
):
    """
    Book one room for `guests` on one dated room availability.

    Prices the booking at the availability's effective price per guest and
    takes one room off `rooms_available`. Raises a ValidationError keyed by
    `availability` when the date is past or its hotel isn't open for
    booking, or when no rooms are left. The check and the update happen
    under a row lock, so two bookings can't both take the last room.
    """
    with transaction.atomic():
        availability = (
            HotelAvailability.objects.open()
            .select_for_update()
            .select_related("room_type")
            .filter(pk=availability.pk)
            .first()
        )
        if availability is None:
            raise ValidationError({"availability": NOT_OPEN})
        _check_room_left(availability)

        booking = HotelBooking.objects.create(
            availability=availability,
            full_name=full_name,
            email=email,
            phone_number=phone_number,
            guests=guests,
            message=message,
            created_by=created_by,
            total_price=availability.effective_price * guests,
        )
        _take_room(availability)

    return booking


def _check_room_left(availability):
    """Raise a ValidationError when a date has no room left."""
    if availability.rooms_available < 1:
        raise ValidationError({"availability": SOLD_OUT})


def _take_room(availability):
    """Take one room off a date whose row the caller has locked."""
    availability.rooms_available -= 1
    availability.save(update_fields=["rooms_available"])


def lock_availability_with_a_room(availability):
    """Lock a date's row and return it, or raise when it has no room left."""
    locked_availability = HotelAvailability.objects.select_for_update().get(
        pk=availability.pk
    )
    _check_room_left(locked_availability)
    return locked_availability


@transaction.atomic
def take_booking_room(booking):
    """
    Take the room of a booking saved without `create_hotel_booking()`.

    Call it once, right after the booking is first saved and in the same
    transaction, so a refused booking isn't kept. A booking saved as
    cancelled takes no room. Raises a ValidationError when none is left.
    """
    if HotelBookingStatus.is_cancelled(booking.status):
        return

    _take_room(lock_availability_with_a_room(booking.availability))


def _give_room_back(booking):
    """Give a booking's room back to its date."""
    HotelAvailability.objects.filter(pk=booking.availability_id).update(
        rooms_available=F("rooms_available") + 1
    )


def _lock_booking(booking):
    """
    Lock a booking's row and return it as it is now.

    The caller's copy may be older than the row: another request may have
    cancelled or confirmed the booking since it was loaded.
    """
    return HotelBooking.objects.select_for_update().get(pk=booking.pk)


@transaction.atomic
def cancel_hotel_booking(booking, *, check_cancellable=True):
    """
    Cancel `booking` and give its room back to the availability.

    Raises a ValidationError when the booking is already cancelled, or when
    `check_cancellable` is set and its status no longer allows a guest or
    owner to cancel. Staff tools pass `check_cancellable=False` to cancel a
    confirmed booking too.

    The status is checked on the locked row, so of several requests at once
    only one cancels. Unsaved changes on `booking` are not saved.
    """
    locked_booking = _lock_booking(booking)
    if HotelBookingStatus.is_cancelled(locked_booking.status):
        raise ValidationError(ALREADY_CANCELLED)
    if check_cancellable and not HotelBookingStatus.can_be_cancelled(locked_booking.status):
        raise ValidationError(CANNOT_BE_CANCELLED)

    locked_booking.status = HotelBookingStatus.CANCELLED
    locked_booking.save(update_fields=["status", "updated_at"])
    _give_room_back(locked_booking)

    for field in ("status", "updated_at"):
        setattr(booking, field, getattr(locked_booking, field))
    return booking


@transaction.atomic
def delete_hotel_booking(booking):
    """Delete `booking`, first giving its room back unless it was cancelled."""
    locked_booking = _lock_booking(booking)
    if not HotelBookingStatus.is_cancelled(locked_booking.status):
        _give_room_back(locked_booking)
    booking.delete()
