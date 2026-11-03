"""Hong Kong general holidays seed list.

Seeded from the GovHK general-holiday gazette. Security Admins maintain future years and company
holidays through ``/api/admin/holidays``; the readiness check warns when the next 60 days are not
covered by any configured holiday year. Verify each year against https://www.gov.hk/en/about/abouthk/holiday/.
"""

from __future__ import annotations

from datetime import date

HK_GENERAL_HOLIDAYS: dict[date, str] = {
    # 2025
    date(2025, 1, 1): "The first day of January",
    date(2025, 1, 29): "Lunar New Year's Day",
    date(2025, 1, 30): "The second day of Lunar New Year",
    date(2025, 1, 31): "The third day of Lunar New Year",
    date(2025, 4, 4): "Ching Ming Festival",
    date(2025, 4, 18): "Good Friday",
    date(2025, 4, 19): "The day following Good Friday",
    date(2025, 4, 21): "Easter Monday",
    date(2025, 5, 1): "Labour Day",
    date(2025, 5, 5): "The Birthday of the Buddha",
    date(2025, 5, 31): "Tuen Ng Festival",
    date(2025, 7, 1): "HKSAR Establishment Day",
    date(2025, 10, 1): "National Day",
    date(2025, 10, 7): "The day following the Chinese Mid-Autumn Festival",
    date(2025, 10, 29): "Chung Yeung Festival",
    date(2025, 12, 25): "Christmas Day",
    date(2025, 12, 26): "The first weekday after Christmas Day",
    # 2026
    date(2026, 1, 1): "The first day of January",
    date(2026, 2, 17): "Lunar New Year's Day",
    date(2026, 2, 18): "The second day of Lunar New Year",
    date(2026, 2, 19): "The third day of Lunar New Year",
    date(2026, 4, 3): "Good Friday",
    date(2026, 4, 4): "The day following Good Friday",
    date(2026, 4, 6): "The day following Ching Ming Festival",
    date(2026, 4, 7): "The day following Easter Monday",
    date(2026, 5, 1): "Labour Day",
    date(2026, 5, 25): "The day following the Birthday of the Buddha",
    date(2026, 6, 19): "Tuen Ng Festival",
    date(2026, 7, 1): "HKSAR Establishment Day",
    date(2026, 9, 26): "The day following the Chinese Mid-Autumn Festival",
    date(2026, 10, 1): "National Day",
    date(2026, 10, 19): "The day following Chung Yeung Festival",
    date(2026, 12, 25): "Christmas Day",
    date(2026, 12, 26): "The first weekday after Christmas Day",
}
