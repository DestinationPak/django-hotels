# Django Hotels

[![PyPI version](https://img.shields.io/pypi/v/django-hotels.svg)](https://pypi.org/project/django-hotels/)
[![Python versions](https://img.shields.io/pypi/pyversions/django-hotels.svg)](https://pypi.org/project/django-hotels/)
[![License](https://img.shields.io/pypi/l/django-hotels.svg)](https://github.com/DestinationPak/django-hotels/blob/main/LICENSE)
[![Unit Tests](https://github.com/DestinationPak/django-hotels/actions/workflows/unit-tests.yml/badge.svg)](https://github.com/DestinationPak/django-hotels/actions/workflows/unit-tests.yml)

A Django app for hotels, room types, availability and bookings. It gives you the models, the business rules
(prices, room counts, who can cancel) and the admin.

It ships no API, views or URLs. You build your own pages or endpoints on its services and querysets, so it
fits any API framework, or none.

## Requirements

- Python 3.11 or newer
- Django 4.2 to 5.2

## Installation

```bash
pip install django-hotels
```

Add it to your installed apps:

```python
# settings.py
INSTALLED_APPS = [
    # ...
    "django_hotels",
]
```

Then create the tables:

```bash
python manage.py migrate
```

If your project has its own location or city model, read
[Use your own location model](#use-your-own-location-model) before you run `migrate` for the first time.

## Quick start

Add a hotel with one room type and one date, then book it:

```python
from datetime import timedelta

from django.utils.timezone import localdate

from django_hotels.models import Hotel, HotelAvailability, HotelBooking, HotelOwner, HotelRoomType
from django_hotels.services import cancel_hotel_booking, create_hotel_booking

owner = HotelOwner.objects.create(name="Karakoram Stays", verified=True)
hotel = Hotel.objects.create(name="Hunza View Inn", owner=owner)
room_type = HotelRoomType.objects.create(hotel=hotel, name="Standard Double", base_price=8000)
availability = HotelAvailability.objects.create(
    room_type=room_type, date=localdate() + timedelta(days=30), rooms_available=3
)

booking = create_hotel_booking(
    availability,
    full_name="Ayesha Khan",
    email="ayesha@example.com",
    phone_number="+923001234567",
    guests=2,
)
booking.total_price  # 16000: the price is per guest

cancel_hotel_booking(booking)  # gives the room back
```

Everything can be managed in the Django admin too, which follows the same rules.

## Models

```
HotelOwner                     the business
└── Hotel                      one property
    ├── HotelImage
    └── HotelRoomType          a kind of room, with its price
        └── HotelAvailability  one date: its price and the rooms left
            └── HotelBooking   a booking by a guest or a signed-in user
```

## Business rules

Change bookings through `django_hotels.services`, so the room count stays correct:

| Service | What it does |
|---|---|
| `create_hotel_booking(availability, ...)` | Books one room and sets the price. Refuses a date that is past, closed or full |
| `cancel_hotel_booking(booking)` | Cancels a pending or unpaid booking and gives the room back. Staff tools can pass `check_cancellable=False` to cancel a confirmed one |
| `delete_hotel_booking(booking)` | Deletes a booking, giving the room back unless it was cancelled |
| `take_booking_room(booking)` | Counts a booking you saved without `create_hotel_booking()` |

They lock the row they change, so two people can't both take the last room. A broken rule raises Django's
`ValidationError`, keyed by field where there is one.

Read through the querysets:

| Query | What it returns |
|---|---|
| `Hotel.objects.active()` | Active hotels of a verified owner, drafts included |
| `HotelAvailability.objects.bookable()` | Dates from today with a room left, at active hotels of a verified owner |
| `HotelAvailability.objects.open()` | The same, whether or not a room is left |
| `HotelBooking.objects.matching_guest(number, email=...)` | A guest's booking, by its number and their email or `otp` |

`matching_guest` never matches on the number alone, so nobody can open a booking by guessing it.

## Users and who manages what

Every link to a user goes to your project's own user model, through Django's `AUTH_USER_MODEL`. There is
nothing extra to set. Pass `created_by=user` to `create_hotel_booking()`
to record who it was, and leave it out for a guest.

`HotelOwner` is the business. It has no login, and the package doesn't decide who may manage it. Link it to your
users in your own project, for example:

```python
# myapp/models.py
from django.conf import settings
from django.db import models


class HotelOwnerMember(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    owner = models.ForeignKey("django_hotels.HotelOwner", on_delete=models.CASCADE)
```

### When a user is deleted

| What they are linked to | What happens |
|---|---|
| A hotel they added | Kept, and its `created_by` becomes empty |
| A booking they made | Kept with its room, and its `created_by` becomes empty |

So `created_by` can be empty. Check for that before you read from it, for example
`hotel.created_by.username`.

A booking still holds the guest's name, email and phone number after their account is gone, as the record of the
business that took it. If your privacy rules ask for more, clear them before you delete the user:

```python
HotelBooking.objects.filter(created_by=user).update(
    full_name="Deleted guest", email="", phone_number="", message=None
)
user.delete()
```

## Use your own location model

`Location` can be replaced with a model from your project:

```python
# settings.py
DJANGO_HOTELS_LOCATION_MODEL = "myapp.City"
```

Set it **before your first `migrate`**, as with `AUTH_USER_MODEL`. [Custom locations](https://github.com/DestinationPak/django-hotels/blob/main/docs/usage/custom-locations.md)
explains how to build or adapt the model.

## Demo data

To try the app with random hotels, on a development database:

```bash
pip install faker
python manage.py generate_hotels --batch_size=10
```

## Documentation

- [Custom locations](https://github.com/DestinationPak/django-hotels/blob/main/docs/usage/custom-locations.md): use your own location model
- [Architecture](https://github.com/DestinationPak/django-hotels/blob/main/docs/development/architecture.md): the models and rules in detail
- [Changelog](https://github.com/DestinationPak/django-hotels/blob/main/CHANGELOG.md): what changed in each version, and what to check when you upgrade

## Related packages

- [django-trips](https://github.com/DestinationPak/django-trips): trips, departures and bookings
- [django-rentals](https://github.com/DestinationPak/django-rentals): vehicle and gear rentals

All three are used by [DestinationPak](https://destinationpak.com), a platform for exploring and booking
travel in Pakistan. They don't depend on each other.

## Contributing

Bug reports, ideas and pull requests are welcome. [CONTRIBUTING.md](https://github.com/DestinationPak/django-hotels/blob/main/CONTRIBUTING.md) explains how to
set up the project and open a pull request. Everyone taking part follows the
[Code of Conduct](https://github.com/DestinationPak/django-hotels/blob/main/CODE_OF_CONDUCT.md).

Found a security problem? Please don't open a public issue. Follow [SECURITY.md](https://github.com/DestinationPak/django-hotels/blob/main/SECURITY.md) instead.

## License

[MIT](https://github.com/DestinationPak/django-hotels/blob/main/LICENSE)
