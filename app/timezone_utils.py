from datetime import datetime, timedelta, timezone
from typing import Optional, Union
import pytz

from .config import settings


def get_default_tz() -> pytz.BaseTzInfo:
    return pytz.timezone(settings.default_timezone)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_tz(tz: Optional[Union[str, pytz.BaseTzInfo]] = None) -> datetime:
    if tz is None:
        tz = get_default_tz()
    elif isinstance(tz, str):
        tz = pytz.timezone(tz)
    return datetime.now(tz)


def to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = get_default_tz().localize(dt)
    return dt.astimezone(timezone.utc)


def to_tz(dt: datetime, tz: Optional[Union[str, pytz.BaseTzInfo]] = None) -> datetime:
    if tz is None:
        tz = get_default_tz()
    elif isinstance(tz, str):
        tz = pytz.timezone(tz)
    if dt.tzinfo is None:
        dt = get_default_tz().localize(dt)
    return dt.astimezone(tz)


def format_datetime_tz(dt: datetime, tz: Optional[Union[str, pytz.BaseTzInfo]] = None) -> str:
    dt_tz = to_tz(dt, tz)
    return dt_tz.strftime("%Y-%m-%d %H:%M:%S %Z%z")


def is_within_business_hours(
    dt: datetime,
    business_start_hour: int = 9,
    business_end_hour: int = 18,
    tz: Optional[Union[str, pytz.BaseTzInfo]] = None
) -> bool:
    dt_tz = to_tz(dt, tz)
    return business_start_hour <= dt_tz.hour < business_end_hour and dt_tz.weekday() < 5


def calculate_wait_seconds_with_tz(
    start_dt: datetime,
    end_dt: datetime,
    respect_business_hours: bool = False,
    tz: Optional[Union[str, pytz.BaseTzInfo]] = None
) -> int:
    start_utc = to_utc(start_dt)
    end_utc = to_utc(end_dt)

    if not respect_business_hours:
        return int((end_utc - start_utc).total_seconds())

    effective_tz = pytz.timezone(settings.default_timezone) if tz is None else (pytz.timezone(tz) if isinstance(tz, str) else tz)

    total_seconds = 0
    current = start_utc

    while current < end_utc:
        current_local = to_tz(current, effective_tz)

        if is_within_business_hours(current_local, tz=effective_tz):
            next_hour = current_local.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            next_utc = to_utc(next_hour)
            step_end = min(next_utc, end_utc)
            total_seconds += int((step_end - current).total_seconds())
            current = step_end
        else:
            next_business_start = current_local.replace(hour=9, minute=0, second=0, microsecond=0)
            if current_local.hour >= 18 or current_local.weekday() >= 5:
                days_ahead = 1
                if current_local.weekday() >= 5:
                    days_ahead = 7 - current_local.weekday()
                else:
                    if current_local.hour >= 18:
                        days_ahead = 1
                next_business_start = next_business_start + timedelta(days=days_ahead)
            current = to_utc(next_business_start)

    return total_seconds


def get_escalation_deadline(
    start_dt: datetime,
    wait_minutes: int,
    respect_business_hours: bool = False,
    tz: Optional[Union[str, pytz.BaseTzInfo]] = None
) -> datetime:
    if not respect_business_hours:
        return to_utc(start_dt) + timedelta(minutes=wait_minutes)

    effective_tz = pytz.timezone(settings.default_timezone) if tz is None else (pytz.timezone(tz) if isinstance(tz, str) else tz)
    remaining_seconds = wait_minutes * 60
    current = to_utc(start_dt)

    while remaining_seconds > 0:
        current_local = to_tz(current, effective_tz)

        if is_within_business_hours(current_local, tz=effective_tz):
            next_hour = current_local.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            next_utc = to_utc(next_hour)
            step_seconds = int((next_utc - current).total_seconds())

            if remaining_seconds <= step_seconds:
                current = current + timedelta(seconds=remaining_seconds)
                remaining_seconds = 0
            else:
                remaining_seconds -= step_seconds
                current = next_utc
        else:
            next_business_start = current_local.replace(hour=9, minute=0, second=0, microsecond=0)
            if current_local.hour >= 18 or current_local.weekday() >= 5:
                days_ahead = 1
                if current_local.weekday() >= 5:
                    days_ahead = 7 - current_local.weekday()
                else:
                    if current_local.hour >= 18:
                        days_ahead = 1
                next_business_start = next_business_start + timedelta(days=days_ahead)
            current = to_utc(next_business_start)

    return current
