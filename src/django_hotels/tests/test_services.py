from datetime import timedelta
from unittest import mock

from django.core.exceptions import ValidationError
from django.db.models import QuerySet
from django.test import TestCase
from django.utils.timezone import localdate

from django_hotels.choices import HotelBookingStatus
from django_hotels.models import HotelAvailability, HotelBooking
from django_hotels.services import (
    ALREADY_CANCELLED,
    CANNOT_BE_CANCELLED,
    NOT_OPEN,
    SOLD_OUT,
    cancel_hotel_booking,
    create_hotel_booking,
    delete_hotel_booking,
)
from django_hotels.tests.factories import HotelAvailabilityFactory, HotelBookingFactory, UserFactory


class CreateHotelBookingTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.guest = {
            "full_name": "Foo Bar",
            "email": "foo@bar.com",
            "phone_number": "+923331234567",
        }

    def test_prices_at_the_room_base_price_per_guest(self):
        availability = HotelAvailabilityFactory(room_type__base_price=8000, price=None)

        booking = create_hotel_booking(availability, guests=3, **self.guest)

        self.assertEqual(booking.total_price, 24000)

    def test_a_date_price_overrides_the_room_base_price(self):
        availability = HotelAvailabilityFactory(room_type__base_price=8000, price=9500)

        booking = create_hotel_booking(availability, guests=2, **self.guest)

        self.assertEqual(booking.total_price, 19000)

    def test_records_who_booked(self):
        user = UserFactory()

        booking = create_hotel_booking(
            HotelAvailabilityFactory(), created_by=user, **self.guest
        )

        self.assertEqual(booking.created_by, user)

    def test_takes_one_room_off_the_availability(self):
        availability = HotelAvailabilityFactory(rooms_available=2)

        create_hotel_booking(availability, guests=3, **self.guest)

        availability.refresh_from_db()
        self.assertEqual(availability.rooms_available, 1)

    def test_rejects_a_sold_out_date(self):
        availability = HotelAvailabilityFactory(rooms_available=1)
        create_hotel_booking(availability, **self.guest)

        with self.assertRaises(ValidationError) as ctx:
            create_hotel_booking(availability, **self.guest)

        self.assertEqual(ctx.exception.message_dict, {"availability": [SOLD_OUT]})
        self.assertEqual(HotelBooking.objects.count(), 1)

    def test_checks_the_stored_count_not_the_passed_instance(self):
        availability = HotelAvailabilityFactory(rooms_available=1)
        stale = HotelAvailability.objects.get(pk=availability.pk)
        create_hotel_booking(availability, **self.guest)

        with self.assertRaises(ValidationError):
            create_hotel_booking(stale, **self.guest)


    def test_rejects_a_past_date(self):
        availability = HotelAvailabilityFactory(date=localdate() - timedelta(days=1), rooms_available=3)

        with self.assertRaises(ValidationError) as ctx:
            create_hotel_booking(availability, **self.guest)

        self.assertEqual(ctx.exception.message_dict, {"availability": [NOT_OPEN]})

    def test_rejects_a_date_at_an_inactive_hotel(self):
        availability = HotelAvailabilityFactory(room_type__hotel__is_active=False, rooms_available=3)

        with self.assertRaises(ValidationError) as ctx:
            create_hotel_booking(availability, **self.guest)

        self.assertEqual(ctx.exception.message_dict, {"availability": [NOT_OPEN]})
        availability.refresh_from_db()
        self.assertEqual(availability.rooms_available, 3)


class CancelHotelBookingTestCase(TestCase):
    def test_cancels_and_gives_the_room_back(self):
        booking = HotelBookingFactory(availability__rooms_available=0)

        cancel_hotel_booking(booking)

        booking.refresh_from_db()
        booking.availability.refresh_from_db()
        self.assertEqual(booking.status, HotelBookingStatus.CANCELLED)
        self.assertEqual(booking.availability.rooms_available, 1)

    def test_rejects_an_already_cancelled_booking(self):
        booking = HotelBookingFactory(
            status=HotelBookingStatus.CANCELLED, availability__rooms_available=0
        )

        with self.assertRaisesMessage(ValidationError, ALREADY_CANCELLED):
            cancel_hotel_booking(booking)

        booking.availability.refresh_from_db()
        self.assertEqual(booking.availability.rooms_available, 0)

    def test_rejects_a_confirmed_booking(self):
        booking = HotelBookingFactory(status=HotelBookingStatus.CONFIRMED)

        with self.assertRaisesMessage(ValidationError, CANNOT_BE_CANCELLED):
            cancel_hotel_booking(booking)


class ChangedHotelBookingTestCase(TestCase):
    """Cancelling or deleting from a copy loaded before another request's change."""

    def make_booking(self, **kwargs):
        """A booking whose date has no rooms left."""
        return HotelBookingFactory(availability__rooms_available=0, **kwargs)

    def stock(self, booking):
        """Rooms left on the booking's date."""
        return HotelAvailability.objects.get(pk=booking.availability_id).rooms_available

    def test_a_copy_loaded_before_another_cancel_changes_nothing(self):
        booking = self.make_booking()
        older_copy = HotelBooking.objects.get(pk=booking.pk)
        cancel_hotel_booking(booking)

        with self.assertRaisesMessage(ValidationError, ALREADY_CANCELLED):
            cancel_hotel_booking(older_copy)

        self.assertEqual(self.stock(booking), 1)

    def test_a_copy_loaded_before_a_confirm_is_rejected(self):
        booking = self.make_booking()
        older_copy = HotelBooking.objects.get(pk=booking.pk)
        HotelBooking.objects.filter(pk=booking.pk).update(status=HotelBookingStatus.CONFIRMED)

        with self.assertRaisesMessage(ValidationError, CANNOT_BE_CANCELLED):
            cancel_hotel_booking(older_copy)

        booking.refresh_from_db()
        self.assertEqual(booking.status, HotelBookingStatus.CONFIRMED)
        self.assertEqual(self.stock(booking), 0)

    def test_deleting_an_older_copy_of_a_cancelled_booking_gives_nothing_back(self):
        booking = self.make_booking()
        older_copy = HotelBooking.objects.get(pk=booking.pk)
        cancel_hotel_booking(booking)

        delete_hotel_booking(older_copy)

        self.assertFalse(HotelBooking.objects.filter(pk=booking.pk).exists())
        self.assertEqual(self.stock(booking), 1)

    def test_cancelling_updates_the_callers_copy(self):
        booking = self.make_booking()

        cancel_hotel_booking(booking)

        saved = HotelBooking.objects.get(pk=booking.pk)
        self.assertEqual(booking.status, HotelBookingStatus.CANCELLED)
        self.assertEqual(booking.updated_at, saved.updated_at)

    def test_every_change_locks_the_booking_first(self):
        original = QuerySet.select_for_update
        for change_booking in (cancel_hotel_booking, delete_hotel_booking):
            with self.subTest(service=change_booking.__name__):
                booking = self.make_booking()
                with mock.patch.object(
                    QuerySet, "select_for_update", autospec=True, side_effect=original
                ) as select_for_update:
                    change_booking(booking)
                self.assertIs(select_for_update.call_args_list[0].args[0].model, HotelBooking)
