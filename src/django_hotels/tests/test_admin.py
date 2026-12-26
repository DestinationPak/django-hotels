from unittest import mock

from django.db.models import QuerySet
from django.test import TestCase
from django.urls import reverse

from django_hotels.admin import REOPEN_NOT_ALLOWED
from django_hotels.choices import HotelBookingStatus
from django_hotels.models import HotelAvailability, HotelBooking
from django_hotels.services import cancel_hotel_booking
from django_hotels.tests.factories import HotelAvailabilityFactory, HotelBookingFactory, UserFactory


def admin_form_data(form):
    """The POST data a browser would send for an unchanged admin form."""
    data = {}
    for name in form.fields:
        bound = form[name]
        value = bound.value()
        widget = bound.field.widget
        if hasattr(widget, "widgets") and hasattr(widget, "decompress"):
            parts = value if isinstance(value, (list, tuple)) else widget.decompress(value)
            for index, part in enumerate(parts):
                data[f"{name}_{index}"] = "" if part is None else part
        elif isinstance(value, bool):
            if value:
                data[name] = "on"
        elif isinstance(value, (list, tuple)):
            data[name] = [str(item) for item in value]
        else:
            data[name] = "" if value is None else value
    return data


class HotelBookingAdminTestCase(TestCase):
    """Cancelling, reopening and deleting a booking in the admin keep rooms in step."""

    def setUp(self):
        super().setUp()
        self.client.force_login(UserFactory(is_staff=True, is_superuser=True))
        self.booking = HotelBookingFactory(
            availability__rooms_available=4, status=HotelBookingStatus.CONFIRMED
        )
        self.availability = self.booking.availability
        self.change_url = reverse("admin:django_hotels_hotelbooking_change", args=[self.booking.pk])

    def post_status(self, status):
        form = self.client.get(self.change_url).context["adminform"].form
        return self.client.post(self.change_url, {**admin_form_data(form), "status": status})

    def rooms_available(self):
        self.availability.refresh_from_db()
        return self.availability.rooms_available

    def test_cancelling_gives_the_room_back(self):
        response = self.post_status(HotelBookingStatus.CANCELLED)

        self.assertEqual(response.status_code, 302)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, HotelBookingStatus.CANCELLED)
        self.assertEqual(self.rooms_available(), 5)

    def test_saving_without_a_status_change_leaves_rooms_alone(self):
        self.post_status(HotelBookingStatus.CONFIRMED)

        self.assertEqual(self.rooms_available(), 4)

    def test_a_cancelled_booking_cannot_be_reopened(self):
        self.post_status(HotelBookingStatus.CANCELLED)

        response = self.post_status(HotelBookingStatus.PENDING)

        self.assertEqual(response.status_code, 200)
        self.assertIn(REOPEN_NOT_ALLOWED, response.context["adminform"].form.errors["status"])
        self.assertEqual(self.rooms_available(), 5)

    def test_the_availability_is_read_only_once_the_booking_exists(self):
        form = self.client.get(self.change_url).context["adminform"].form

        self.assertNotIn("availability", form.fields)

    def test_deleting_a_live_booking_gives_the_room_back(self):
        delete_url = reverse("admin:django_hotels_hotelbooking_delete", args=[self.booking.pk])

        self.client.post(delete_url, {"post": "yes"})

        self.assertFalse(HotelBooking.objects.filter(pk=self.booking.pk).exists())
        self.assertEqual(self.rooms_available(), 5)

    def test_bulk_delete_skips_cancelled_bookings(self):
        cancelled = HotelBookingFactory(availability=self.availability, status=HotelBookingStatus.CANCELLED)

        self.client.post(
            reverse("admin:django_hotels_hotelbooking_changelist"),
            {"action": "delete_selected", "_selected_action": [self.booking.pk, cancelled.pk], "post": "yes"},
        )

        self.assertFalse(HotelBooking.objects.exists())
        self.assertEqual(self.rooms_available(), 5)

    def test_a_cancel_finished_while_waiting_for_the_lock_is_kept(self):
        """Whatever staff submit, it neither undoes the cancel nor repeats it."""
        original = QuerySet.select_for_update
        for status in (HotelBookingStatus.PENDING, HotelBookingStatus.CANCELLED):
            HotelAvailability.objects.filter(pk=self.availability.pk).update(rooms_available=4)
            booking = HotelBookingFactory(availability=self.availability, status=HotelBookingStatus.PENDING)
            change_url = reverse("admin:django_hotels_hotelbooking_change", args=[booking.pk])
            form = self.client.get(change_url).context["adminform"].form

            def cancel_first(queryset, *args, **kwargs):
                """Let another cancel finish just before the admin gets the lock."""
                locking.side_effect = original
                cancel_hotel_booking(HotelBooking.objects.get(pk=booking.pk))
                return original(queryset, *args, **kwargs)

            with self.subTest(status=status), mock.patch.object(
                QuerySet, "select_for_update", autospec=True, side_effect=cancel_first
            ) as locking:
                self.client.post(change_url, {**admin_form_data(form), "status": status})

                booking.refresh_from_db()
                self.assertEqual(booking.status, HotelBookingStatus.CANCELLED)
                self.assertEqual(self.rooms_available(), 5)

    def add_booking(self, **fields):
        """Submit the add form for a booking made by phone."""
        add_url = reverse("admin:django_hotels_hotelbooking_add")
        form = self.client.get(add_url).context["adminform"].form
        guest = {
            **{"availability": self.availability.pk},
            "full_name": "Phone Guest",
            "email": "phone@example.com",
            "phone_number": "+923331234567",
        }
        return self.client.post(add_url, {**admin_form_data(form), **guest, **fields})

    def test_a_new_booking_takes_its_room_and_cancelling_gives_it_back(self):
        HotelAvailability.objects.update(rooms_available=3)

        self.assertEqual(self.add_booking().status_code, 302)
        self.assertEqual(self.rooms_available(), 2)

        booking = HotelBooking.objects.get(full_name="Phone Guest")
        cancel_hotel_booking(booking)
        self.assertEqual(self.rooms_available(), 3)

    def test_a_new_booking_already_cancelled_takes_nothing(self):
        HotelAvailability.objects.update(rooms_available=3)

        self.add_booking(status=HotelBookingStatus.CANCELLED)

        self.assertTrue(HotelBooking.objects.filter(full_name="Phone Guest").exists())
        self.assertEqual(self.rooms_available(), 3)

    def test_a_new_booking_is_refused_when_nothing_is_left(self):
        HotelAvailability.objects.update(rooms_available=0)

        response = self.add_booking()

        self.assertIn("availability", response.context["adminform"].form.errors)
        self.assertFalse(HotelBooking.objects.filter(full_name="Phone Guest").exists())


class HotelAvailabilityAdminTestCase(TestCase):
    """Saving a date in the admin keeps the rooms taken or given back meanwhile."""

    def setUp(self):
        super().setUp()
        self.client.force_login(UserFactory(is_staff=True, is_superuser=True))
        self.availability = HotelAvailabilityFactory(rooms_available=5)
        self.change_url = reverse(
            "admin:django_hotels_hotelavailability_change", args=[self.availability.pk]
        )

    def save_after_a_booking(self, **edits):
        """Open the page, let a booking take one, then submit the page."""
        form = self.client.get(self.change_url).context["adminform"].form
        data = {**admin_form_data(form), "initial-rooms_available": 5, **edits}
        HotelAvailability.objects.filter(pk=self.availability.pk).update(rooms_available=4)

        response = self.client.post(self.change_url, data)

        self.assertEqual(response.status_code, 302)
        self.availability.refresh_from_db()

    def test_an_edit_of_the_price_keeps_the_current_count(self):
        self.save_after_a_booking(price=9000)

        self.assertEqual(self.availability.price, 9000)
        self.assertEqual(self.availability.rooms_available, 4)

    def test_a_typed_count_is_saved(self):
        self.save_after_a_booking(rooms_available=8)

        self.assertEqual(self.availability.rooms_available, 8)

    def test_a_new_date_is_saved_with_its_count(self):
        add_url = reverse("admin:django_hotels_hotelavailability_add")
        form = self.client.get(add_url).context["adminform"].form
        parent = {"room_type": self.availability.room_type_id}
        day = self.availability.date.replace(year=self.availability.date.year + 1, day=1)

        self.client.post(add_url, {**admin_form_data(form), **parent, "date": day, "rooms_available": 3})

        self.assertEqual(HotelAvailability.objects.get(date=day).rooms_available, 3)
