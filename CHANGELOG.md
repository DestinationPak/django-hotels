# Changelog

All notable changes to this project are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [1.5.0] - 2026-12-27

### Changed
- Deleting a user keeps the hotels they added and the bookings they made, and
  empties `created_by` on them. Before, it deleted those hotels with everyone's
  bookings on them, and the user's own bookings without giving their room
  back. Needs a migration.
- **Check when upgrading:** `Hotel.created_by` can now be empty, so code such as
  `hotel.created_by.username` must allow for `None`. To delete a user's hotels
  or bookings with them, as before, delete those first.

### Documentation
- Rewrote the README around installing and using the package, and moved the
  longer parts to `docs/usage/`.

## [1.4.0] - 2026-12-26

### Added
- `services.take_booking_room(booking)`, which takes the room of a booking saved
  without `create_hotel_booking()`. Call it in the transaction that saves it.

### Fixed
- A booking added in the admin now takes its room. Before, it took none, yet
  cancelling or deleting it gave one back, so the count grew. Adding one is
  refused when the date has none left: raise the count first. Bookings
  already added this way are not corrected.
- `services.cancel_hotel_booking()` and `services.delete_hotel_booking()` lock
  the booking and read its status again before acting. Before, several
  requests at once each gave the room back, and a cancel could overwrite a
  booking that had just been confirmed.
- The admin's booking and availability pages lock the row before saving it.
  Two staff cancelling a booking at once gave its room back twice, and an
  edit saved as a booking was cancelled could undo the cancel.
- Saving an availability in the admin keeps the current `rooms_available`
  unless someone edited it. Before, it put back the count the page was
  opened with, losing any booking or cancel made since.

### Changed
- Cancelling saves a freshly loaded booking, so `post_save` receivers no
  longer get the object passed in, and it takes one more query. Deleting
  takes one more too.
- Cancelling or deleting a booking that is already deleted raises
  `HotelBooking.DoesNotExist`.

## [1.3.0] - 2026-09-25

### Added
- A `check_cancellable` keyword on the cancel service. Staff tools pass
  `cancel_hotel_booking(..., check_cancellable=False)` to cancel a booking in any live status, not only one a guest
  could still cancel.
- `delete_hotel_booking()`: deletes a booking, first giving its room back unless it was
  already cancelled.

### Fixed
- The admin changed a booking's status or deleted it without touching
  capacity, so room were lost for good. Cancelling or deleting in the
  admin (including the bulk delete action) now goes through the services,
  a cancelled booking can't be reopened, and `availability` are read-only on an
  existing booking.

## [1.2.0] - 2026-09-25

### Added
- `HotelAvailability.objects.open()`: dates a guest may book, whether or
  not rooms are left (today onwards, active room type, active hotel,
  verified owner).

### Fixed
- `bookable()` included past dates; it is now `open()` with a room left.
- `create_hotel_booking()` accepted a past date, or a date at an inactive
  hotel or room type or an unverified owner. It now raises
  `ValidationError({"availability": ...})` for any date outside `open()`.

## [1.1.0] - 2026-09-25

### Added
- `django_hotels.services.cancel_hotel_booking()`: cancels a `PENDING` or
  `WAITING_PAYMENT` booking and gives its room back. Raises
  `ValidationError` for any other status.

### Changed
- `create_hotel_booking()` now checks availability: a booking takes one
  room off `rooms_available`, under a row lock, and raises
  `ValidationError({"availability": ...})` when no rooms are left.
  Cancel through `cancel_hotel_booking()` rather than setting the status
  directly, or the room isn't given back.

## [1.0.0] - 2026-09-25

The package now ships the hotels domain only: models, querysets, services,
admin and migrations. Build your own API on `django_hotels.services` and the
model querysets (see the README's "Business rules"). Pin
`django-hotels<1` to keep the old API.

### Removed
- `django_hotels.api`: every view, serializer and filter, deprecated since
  0.4.0.
- `django_hotels.urls`, so the package no longer mounts any URLs.
- The `djangorestframework`, `django-filter` and `drf-spectacular`
  dependencies.

## [0.4.0] - 2026-09-25

### Added
- `django_hotels.services.create_hotel_booking()`, the booking rule that
  used to live only in `HotelBookingCreateSerializer.create()`: prices the
  booking at the availability's effective price per guest. It doesn't
  check or reduce `rooms_available` yet.
- `HotelAvailability.objects.bookable()` (in stock, room type active,
  hotel active, owner verified, earliest date first) and
  `HotelBooking.objects.matching_guest(number, otp=..., email=...)` (the
  guest lookup, never on `number` alone). The API views call these, so API
  behaviour is unchanged.

### Deprecated
- `django_hotels.api` and `django_hotels.urls`. Importing
  `django_hotels.api` now emits a `DeprecationWarning`. Both are removed in
  1.0.0, which ships the domain only; build your own API on
  `django_hotels.services` and the querysets.

### Changed
- The package description now calls it a Django app rather than a REST
  API.
- Dropped the `djangorestframework` ceiling entirely (`>=3.16,<3.17` to
  `>=3.16`). The ceiling was blocking consumers from picking up 3.17.2's
  fix for GHSA-2m8g-3cmr-wg3w (a bypass of Django's
  `DATA_UPLOAD_MAX_MEMORY_SIZE` when parsing oversized JSON/urlencoded
  bodies through DRF's `request.data`) and GHSA-g47c-3xmw-q6m2
  (`AdminRenderer` disclosing GET-protected data on an invalid write
  request), and DRF has no known-breaking major version to guard
  against right now, so a floor is enough - consumers can resolve
  whatever DRF version they actually want.
- Dropped the `django-filter` ceiling entirely (`>=23.2,<25.2` to
  `>=23.2`). `django-filter` uses CalVer (23.x/24.x/25.x/26.x, no
  semver breaking-major signal), and the ceiling was already stale -
  the latest release (`26.1`) was past it - so it was silently blocking
  upgrades for no protective reason.

## [0.3.2] - 2026-08-29

### Changed
- `Development Status :: 4 - Beta` classifier, up from `3 - Alpha` - the
  package has been running in destipak's own production stack, so `Alpha`
  was undercutting its actual maturity to anyone checking PyPI.

## [0.3.1] - 2026-08-29

### Changed
- Migrated packaging from `setup.py`/`setup.cfg`/`MANIFEST.in` to a single
  `pyproject.toml` (PEP 621), and moved the importable app to `src/
  django_hotels/` (the throwaway dev project shell is now `devsite/`,
  renamed from `django-hotels/` to stop the two from being confused with
  each other or with the published package).
- `__version__` is now derived from the git tag at build time via
  `setuptools-scm`, instead of being a hand-maintained string in
  `__init__.py` that the release workflow patched with `sed`. The release
  workflow now fails outright if the tag doesn't match the version
  setuptools-scm computes, rather than silently patching around a mismatch.
- Runtime and dev dependencies are declared once, in `pyproject.toml`
  (`[project.dependencies]` / `[project.optional-dependencies] dev`/`docs`)
  - `requirements.txt`/`requirements-dev.txt` are gone, and CI/Docker both
    install via `pip install -e ".[dev]"` instead.
- `.dockerignore` was leftover Node/JS cookiecutter boilerplate
  (`node_modules`, `.eslintrc.json`, `.npmignore`, `commitlint.config.js`)
  that also excluded `README.md`/`LICENSE` from the build context - broken
  now that `pyproject.toml` needs both present to build package metadata.
  Replaced with a Python-appropriate ignore list.

### Fixed
- The `Quality` CI workflow's pylint step (`python -m run_lint.py`) was
  invalid syntax - `-m` takes a module name, not a filename, so it raised
  `ModuleNotFoundError` on every run and pylint never actually executed.
- `run_lint.py` was passing all of its pylint flags as one joined string
  instead of separate list items, so `--load-plugins pylint_django` and
  `--django-settings-module` were silently never applied - Django-specific
  lint checks have never actually been active.
- `.pylintrc` set `suggestion-mode`, an option pylint 4.x removed; every
  lint run errored on an unrecognized option.
- `[tool.setuptools.packages.find]`'s `exclude` alone doesn't stop
  PEP 621's default `include-package-data = true` (combined with
  setuptools-scm's git-file-finder) from sweeping every git-tracked file
  under a found package's directory into the wheel as package data -
  `django_hotels.api.tests` (this package's own internal API test suite,
  not documented as consumer-facing) was leaking into the built wheel
  despite being listed under `exclude`. `include-package-data` is now
  explicitly disabled; `django_hotels.tests` (the factories module, which
  *is* documented as consumer-facing) still ships as intended.
- Removed the `Makefile`'s `publish.test`/`publish.prod` targets - a
  second, local release path that both duplicated `release.yaml`'s CI
  pipeline via a deprecated `setup.py sdist bdist_wheel` invocation and
  bypassed its version-gate and PyPI Trusted Publishing (OIDC) entirely in
  favor of a locally-stored token. It also predated the `src/` layout
  migration and would have deleted the real package (`rm -rf
  src/django_hotels`) if run today.

### Added
- `pyproject.toml`'s `docs` extra (`sphinx`, `myst-parser`, `furo`) and a
  `docs/` Sphinx scaffold, publishable to Read the Docs.
- `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` (Contributor Covenant), and
  `SECURITY.md` (vulnerability disclosure process).
- A `Development Status :: 3 - Alpha` classifier - previously absent
  entirely, despite being one of the most visible fields on a package's
  PyPI page.

## [0.3.0] - 2026-08-29

### Added
- Availability search endpoint (`availabilities/`), filterable by
  `?hotel=`, `?room_type=`, `?date_from=`, `?date_to=` in any combination.
- Additional `HotelViewSet` catalog filtering (`?owner=`, `?location=`).
- `AbstractLocation`, split out of `Location` so a consumer building a
  brand-new custom Location model can inherit it directly instead of
  writing a `LocationAdapter` subclass.
- `DATABASES` is now configurable via a `DATABASE_ENGINE` env var
  (defaulting to SQLite), matching the pattern well-known reusable Django
  apps (django-oscar, wagtail) use. `docker-compose.yml`'s `database`
  (MySQL) service is now behind a `mysql` Compose profile, so `make
  dev.up` runs against SQLite with no MySQL container at all unless
  explicitly opted into.

### Removed
- `Hotel.city` (the original free-text location `CharField`), now that
  `Hotel.location` is fully wired up. A prior migration best-effort
  backfilled `location` from `city` by name before this field was dropped.

### Fixed
- `make test` was silently running against real MySQL instead of SQLite -
  `settings/test.py` swaps in an in-memory SQLite `DATABASES`, but
  `docker-compose.yml`'s `web` service set `DJANGO_SETTINGS_MODULE` as a
  container-wide env var, which pytest-django only uses as a fallback
  (`os.environ.setdefault`) and therefore never actually overrode.
- CI's `Unit Tests` workflow now actually runs `pytest` - its last step was
  a copy-paste of the `Quality` workflow's lint command, so no test in the
  suite ever ran on pull requests.
- `setup.py`/`setup.cfg` no longer duplicate (and drift from) each other's
  package metadata; `setup.cfg` is now the single source of truth.
- Published `install_requires` now actually matches the code's imports:
  adds `swapper` and `drf-spectacular` (both imported by the app but
  missing from `0.1.0`'s metadata), drops `mysqlclient` and `setuptools`
  (neither is imported by this package - a consuming project's own DB
  driver choice shouldn't be forced on it).
- `packages = find:` no longer sweeps the dev-only `django-hotels` project
  shell and local `settings` package into the built wheel/sdist alongside
  the real `django_hotels` app.
- `LICENSE` no longer attributes the project to "The Python Packaging
  Authority" (leftover cookiecutter boilerplate).

### Changed
- Local dev/test settings (`settings/test.py`) now default to an in-memory
  SQLite database instead of requiring a running MySQL server - nothing in
  this package's models/migrations is MySQL-specific. `settings/common.py`
  (Docker/local-server dev) is unaffected and still targets MySQL.
- CI now runs the suite across a Python 3.11/3.12/3.13 x Django 4.2/5.2
  matrix instead of a single pinned combination.
- `django-filter` is capped at `<25.2` (25.2 dropped Django 4.2 support) so
  the declared `Django>=4.2,<6.0` support range is one that's actually
  installable and tested, not just asserted.

## [0.2.0]

### Added
- Authenticated booking retrieve/update endpoint.
- Model factories for tests (`django_hotels/tests/factories.py`), matching
  `django-trips`' testing convention - documented as the convention for
  all new tests going forward.

### Fixed
- Guest booking lookup no longer allows enumerating bookings by reference
  number alone (IDOR) - lookup now also requires the booking's own email
  (or an OTP).
- `HotelBookingCreateSerializer` now correctly sets `created_by` for
  authenticated users, not just guests.

## [0.1.0]
Initial release: hotels/room-types/availability/booking models, a public
read-only catalog API, guest booking create/lookup, and a swappable
`Location` model.
