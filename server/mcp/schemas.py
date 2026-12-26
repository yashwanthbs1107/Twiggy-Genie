"""What the MCP tools return. Clients receive these as the tools' output schemas."""

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict


class Result(BaseModel):
    # Details that are not listed here are passed on as they are.
    model_config = ConfigDict(extra="allow")


class Dish(Result):
    id: str
    restaurant_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: Optional[int] = None
    restaurant_name: Optional[str] = None


class Restaurant(Result):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    eta_minutes: Optional[int] = None
    sample_dishes: list[Dish] = []


class DishResults(Result):
    dishes: list[Dish]
    note: Optional[str] = None


class RestaurantResults(Result):
    restaurants: list[Restaurant]
    note: Optional[str] = None


class Menu(Result):
    restaurant: Restaurant
    dishes: list[Dish]
    excluded_count: int


class CartItem(Result):
    cart_item_id: str
    dish: Dish
    qty: int
    line_total: int


class Cart(Result):
    cart_id: str
    restaurant_id: Optional[str]
    restaurant_name: Optional[str]
    items: list[CartItem]
    total: int
    item_count: int


class OrderItem(Result):
    dish_id: str
    name: str
    price: int
    qty: int


class OrderPreview(Result):
    confirmation_id: str
    restaurant_id: str
    restaurant_name: str
    items: list[OrderItem]
    total: int
    eta_minutes: int
    expires_at: str
    requires_budget_confirmation: bool
    note: Optional[str] = None


class Order(Result):
    order_id: str
    restaurant_id: str
    restaurant_name: Optional[str]
    items: list[OrderItem]
    total: int
    eta_minutes: int
    status: Literal[
        "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"
    ]
    placed_at: str


class OrderHistory(Result):
    orders: list[Order]
    usual: list[Dish]


class Profile(Result):
    user: dict
