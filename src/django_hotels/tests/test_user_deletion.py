from django.contrib import admin
from django.test import RequestFactory, TestCase

from django_hotels.models import Hotel
from django_hotels.services import cancel_hotel_booking, create_hotel_booking
from django_hotels.tests.factories import HotelAvailabilityFactory, UserFactory


class UserDeletionTestCase(TestCase):
    """Deleting a user keeps the hotels they added and the bookings they made."""

    @classmethod
    def setUpTestData(cls):
        """A guest's booking on a hotel that someone else added."""
        cls.hotel_creator = UserFactory()
        cls.guest = UserFactory()
        cls.availability = HotelAvailabilityFactory(
            room_type__hotel__created_by=cls.hotel_creator, rooms_available=4
        )
        cls.hotel = cls.availability.room_type.hotel
        cls.booking = create_hotel_booking(
            cls.availability,
            full_name="Ayesha Khan",
            email="ayesha@example.com",
            phone_number="+923001234567",
            created_by=cls.guest,
        )

    def test_deleting_the_creator_keeps_the_hotel_and_its_bookings(self):
        """The hotel loses only its creator, and its booking keeps its guest."""
        self.hotel_creator.delete()

        self.hotel.refresh_from_db()
        self.booking.refresh_from_db()
        self.assertIsNone(self.hotel.created_by)
        self.assertEqual(self.booking.created_by, self.guest)

    def test_deleting_the_guest_keeps_the_booking_and_its_room(self):
        """The booking still holds its room, and cancelling gives it back once."""
        self.guest.delete()

        self.booking.refresh_from_db()
        self.availability.refresh_from_db()
        self.assertIsNone(self.booking.created_by)
        self.assertEqual(self.booking.email, "ayesha@example.com")
        self.assertEqual(self.availability.rooms_available, 3)

        cancel_hotel_booking(self.booking)
        self.availability.refresh_from_db()
        self.assertEqual(self.availability.rooms_available, 4)

    def test_the_admin_saves_a_hotel_without_a_creator(self):
        """Staff can still edit a hotel whose creator was deleted."""
        request = RequestFactory().get("/")
        request.user = UserFactory(is_staff=True, is_superuser=True)
        form_class = admin.site.get_model_admin(Hotel).get_form(request)
        self.assertFalse(form_class.base_fields["created_by"].required)
