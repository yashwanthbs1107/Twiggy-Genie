export interface User {
  id: string
  name?: string
  email?: string
  city?: string | null
  address?: string
  diet?: string | null
  allergens?: string[]
  budget?: number | null
}

export interface Dish {
  restaurant_id: string
  id: string
  name: string
  veg_type: 'veg' | 'egg' | 'nonveg'
  spice_level: number
  allergens: string[]
  price: number
  rating: number
}

export interface Restaurant {
  id: string
  name: string
  city: string
  cuisine: string
  description?: string
  rating: number
  open_hours: string
  is_open: boolean
  price_band: number
  eta_minutes: number
  sample_dishes?: Dish[]
}

export interface CartItem {
  cart_item_id: string
  dish: Dish
  qty: number
  line_total: number
}

export interface Cart {
  restaurant_id: string | null
  restaurant_name: string | null
  items: CartItem[]
  total: number
  item_count: number
}

export interface Order {
  id: string
  restaurant_name: string | null
  items: { dish_id: string; name: string; price: number; qty: number }[]
  total: number
  eta_minutes: number
  status: string
  placed_at: string
}

export interface Conversation {
  id: string
  title: string
  updated_at: string
}
