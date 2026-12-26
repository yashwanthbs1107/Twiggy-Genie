/* Describes what Genie is doing right now, using the details of each step. */

type Details = Record<string, unknown>

/** One finished or running step, as listed above a reply. */
export interface Step {
  name: string
  label: string
  result?: string
  failed?: boolean
}

const text = (value: unknown) => (typeof value === 'string' ? value.trim() : '')

const count = (value: unknown) => (Array.isArray(value) ? value.length : 0)

/** For example "dosa dishes in Bengaluru under ₹300". */
function searchPhrase(args: Details, noun: string) {
  const city = text(args.city)
  const price = Number(args.max_price)
  const minutes = Number(args.max_eta_minutes)
  const spicy = Number(args.spice_level_min) >= 3 && 'spicy'

  return [
    spicy,
    text(args.query) || text(args.cuisine),
    noun,
    city && `in ${city}`,
    price > 0 && `under ₹${price}`,
    minutes > 0 && `within ${minutes} min`,
  ].filter(Boolean).join(' ')
}

export function describeStep(name: string, args: Details = {}): string {
  switch (name) {
    case 'get_profile':
      return 'Checking your preferences...'
    case 'update_profile_city':
      return `Switching your city to ${text(args.city) || 'the new one'}...`
    case 'search_dishes':
      return `Looking for ${searchPhrase(args, 'dishes')}...`
    case 'search_restaurants':
      return `Looking for ${searchPhrase(args, 'restaurants')}...`
    case 'get_menu':
      return 'Opening the menu...'
    case 'add_to_cart':
      return 'Adding that to your cart...'
    case 'update_cart_item':
      return Number(args.qty) === 0 ? 'Taking that out of your cart...' : 'Changing your cart...'
    case 'view_cart':
      return 'Checking your cart...'
    case 'preview_order':
      return 'Working out your total and delivery time...'
    case 'place_order':
      return 'Placing your order...'
    case 'get_my_orders':
      return 'Looking at your past orders...'
    case 'track_order':
      return 'Finding out where your order is...'
    case 'cancel_order':
      return 'Cancelling your order...'
    default:
      return 'Working on it...'
  }
}

/** What a step gave, in a few words. */
export function summarizeResult(name: string, data: Details = {}): string {
  const found = data.dishes ?? data.restaurants

  if (Array.isArray(found)) {
    return data.matched === false || found.length === 0 ? 'no exact match' : `${found.length} found`
  }
  if (['add_to_cart', 'update_cart_item', 'view_cart', 'preview_order'].includes(name)) {
    return `total ₹${Number(data.total)}`
  }

  return ''
}

export function describeResult(
  name: string,
  args: Details = {},
  data: Details = {},
  isError = false,
): string {
  if (isError) return 'Hmm, let me try that another way...'

  if (name === 'search_dishes' || name === 'search_restaurants') {
    const dishes = name === 'search_dishes'
    // When nothing matched, the results are other dishes to suggest instead.
    const found = data.matched === false ? 0 : count(dishes ? data.dishes : data.restaurants)
    const noun = `${dishes ? 'dish' : 'restaurant'}${found === 1 ? '' : dishes ? 'es' : 's'}`

    if (data.hidden === true) {
      return `${text(args.query)} doesn't fit your diet or allergies, thinking of something close...`
    }

    // Searches are quick, so this is the message people get to read. Repeat what was searched.
    return found === 0
      ? `No ${searchPhrase(args, noun)}, thinking of something close...`
      : `Found ${found} ${searchPhrase(args, noun)}, picking the best for you...`
  }

  if (name === 'get_menu') {
    const restaurant = text((data.restaurant as Details | undefined)?.name)
    return `Going through the menu${restaurant && ` at ${restaurant}`}, ${count(data.dishes)} dishes to choose from...`
  }

  return 'Putting it all together...'
}
