
from typing import Optional

from fastapi import APIRouter, Depends, Query, HTTPException

from server.middleware import require_auth
from server.services.catalog import (
    search_restaurants,
    get_menu,
)


restaurants_router = APIRouter()


@restaurants_router.get("", include_in_schema=False)
@restaurants_router.get("/")
def list_restaurants(
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    veg_only: bool = False,
    max_price: Optional[float] = None,
    min_rating: Optional[float] = None,
    max_eta_minutes: Optional[float] = None,
    spice_level_min: Optional[int] = Query(
        default=None,
        ge=1,
        le=5,
    ),
    spice_level_max: Optional[int] = Query(
        default=None,
        ge=1,
        le=5,
    ),
    query: Optional[str] = None,
    limit: Optional[int] = Query(
        default=None,
        ge=1,
        le=100,
    ),
    user=Depends(require_auth),
):
    filters = {
        "city": city,
        "cuisine": cuisine,
        "veg_only": veg_only,
        "max_price": max_price,
        "min_rating": min_rating,
        "max_eta_minutes": max_eta_minutes,
        "spice_level_min": spice_level_min,
        "spice_level_max": spice_level_max,
        "query": query,
        "limit": limit,
    }

    return search_restaurants(
        user,
        filters,
    )


@restaurants_router.get("/{restaurant_id}/menu")
def restaurant_menu(
    restaurant_id: str,
    veg_only: bool = False,
    max_price: Optional[float] = None,
    spice_level_max: Optional[int] = Query(
        default=None,
        ge=1,
        le=5,
    ),
    query: Optional[str] = None,
    user=Depends(require_auth),
):
    filters = {
        "veg_only": veg_only,
        "max_price": max_price,
        "spice_level_max": spice_level_max,
        "query": query,
    }

    menu = get_menu(
        user,
        restaurant_id,
        filters,
    )

    if not menu:
        raise HTTPException(
            status_code=404,
            detail={
                "error": "not_found",
                "message": "We couldn't find that restaurant.",
            },
        )

    return menu
