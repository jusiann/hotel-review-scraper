"""Registry of all independent Turkish hotel review collectors."""

from __future__ import annotations

from typing import Dict, Type

from src.collectors.apify_collector import ApifyGoogleMapsCollector, ApifyTripAdvisorCollector
from src.collectors.base import BaseCollector
from src.collectors.google_places_collector import GooglePlacesCollector
from src.collectors.hasdata_collector import HasDataCollector
from src.collectors.hf_gmaps_hotels_collector import HuggingFaceTurkishGmapsHotelsCollector
from src.collectors.local_json_collector import LocalJsonCollector
from src.collectors.outscraper_collector import OutscraperCollector
from src.collectors.playwright_collector import PlaywrightCssCollector, PlaywrightGoogleMapsCollector
from src.collectors.searchapi_collector import SearchApiCollector
from src.collectors.serpapi_collector import SerpApiCollector
from src.collectors.serper_collector import SerperCollector
from src.collectors.tripadvisor_api_collector import TripAdvisorApiCollector

COLLECTOR_REGISTRY: Dict[str, Type[BaseCollector]] = {
    "hf_gmaps_hotels": HuggingFaceTurkishGmapsHotelsCollector,
    "serper": SerperCollector,
    "serpapi": SerpApiCollector,
    "hasdata": HasDataCollector,
    "searchapi": SearchApiCollector,
    "outscraper": OutscraperCollector,
    "apify_tripadvisor": ApifyTripAdvisorCollector,
    "apify_google_maps": ApifyGoogleMapsCollector,
    "tripadvisor_api": TripAdvisorApiCollector,
    "google_places": GooglePlacesCollector,
    "local_json": LocalJsonCollector,
    "playwright_gmaps": PlaywrightGoogleMapsCollector,
    "playwright_css": PlaywrightCssCollector,
}

__all__ = ["COLLECTOR_REGISTRY", "BaseCollector"]
