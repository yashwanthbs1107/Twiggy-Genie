/* Photos show a cuisine, not a particular restaurant's food. */

const photos: Record<string, string[]> = {
  Biryani: ['biryani-3', 'biryani-1', 'biryani-2'],
  Chinese: ['chinese-1', 'chinese-2', 'chinese-3'],
  Desserts: ['desserts-1', 'desserts-2', 'desserts-3'],
  Healthy: ['healthy-2', 'healthy-1'],
  'North Indian': ['north-indian-2', 'north-indian-3', 'north-indian-1'],
  Seafood: ['seafood-1', 'seafood-2'],
  'South Indian': ['south-indian-2', 'south-indian-1'],
  'Street Food': ['street-food-1', 'street-food-2', 'street-food-3'],
}

export const cuisines = Object.keys(photos)

/** The same restaurant always gets the same photo. */
export function cuisinePhoto(cuisine: string, restaurantId = ''): string {
  const options = photos[cuisine] ?? ['north-indian-1']
  // Cities take turns in the IDs, so a city's restaurants are six apart.
  const number = Math.floor(Number(restaurantId.replace(/\D/g, '')) / 6)
  return `/food/${options[number % options.length]}.jpg`
}
