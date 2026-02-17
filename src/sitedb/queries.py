import logging
from typing import Optional

import requests

PREFIX = "https://kdaminov.ru/olympbot"
REQUEST_TIMEOUT_SECONDS = 20

session = requests.Session()

activity_data: dict[int, dict] = {}
subject_name_by_id: dict[int, str] = {}
subjects_id_by_name: dict[str, int] = {}


def _fetch_json(endpoint: str, params: Optional[list[tuple[str, int]]] = None):
    url = f"{PREFIX}/{endpoint.strip('/')}/"
    try:
        response = session.get(url, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as error:
        logging.error("Request to %s failed: %s", url, error)
    except ValueError as error:
        logging.error("Invalid JSON from %s: %s", url, error)
    return None


def _to_int_list(raw) -> list[int]:
    if not isinstance(raw, list):
        return []
    result = []
    for item in raw:
        try:
            result.append(int(item))
        except (TypeError, ValueError):
            continue
    return result


def all_activities() -> dict[int, dict]:
    raw = _fetch_json("all_activities")
    if not isinstance(raw, dict):
        return {}
    return {int(key): value for key, value in raw.items()}


def all_subjects() -> dict[int, str]:
    raw = _fetch_json("all_subjects")
    if not isinstance(raw, dict):
        return {}
    return {int(key): str(value) for key, value in raw.items()}


def get_activity_data(force_refresh: bool = False) -> dict[int, dict]:
    global activity_data
    if force_refresh or not activity_data:
        activity_data = all_activities()
    return activity_data


def get_subject_name_by_id(force_refresh: bool = False) -> dict[int, str]:
    global subject_name_by_id
    if force_refresh or not subject_name_by_id:
        subject_name_by_id = all_subjects()
    return subject_name_by_id


def get_subjects_id_by_name(force_refresh: bool = False) -> dict[str, int]:
    global subjects_id_by_name
    if force_refresh or not subjects_id_by_name:
        subjects = get_subject_name_by_id(force_refresh=force_refresh)
        subjects_id_by_name = {name: subject_id for subject_id, name in subjects.items()}
    return subjects_id_by_name


def post_filter(activities: list[int], subjects: list[int]) -> list[int]:
    params: list[tuple[str, int]] = []
    params.extend(("activity_id", activity_id) for activity_id in activities)
    params.extend(("subject_id", subject_id) for subject_id in subjects)
    return _to_int_list(_fetch_json("post_filter", params=params))


def event_filter(activity_id: int) -> list[int]:
    return _to_int_list(_fetch_json("event_filter", params=[("activity_id", activity_id)]))
