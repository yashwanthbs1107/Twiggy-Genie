/* Choices the server understands, with the wording shown to people. */

export const cities = ['Bengaluru', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune']

export const diets = [
  { value: 'veg', label: 'Vegetarian', description: 'No meat, fish or eggs' },
  { value: 'jain', label: 'Jain', description: 'Vegetarian, Jain-friendly' },
  { value: 'eggetarian', label: 'Eggetarian', description: 'Vegetarian plus eggs' },
  { value: 'nonveg', label: 'Non-vegetarian', description: 'Everything' },
]

export const allergens = [
  { value: 'peanut', label: 'Peanuts' },
  { value: 'tree_nut', label: 'Tree nuts' },
  { value: 'dairy', label: 'Dairy' },
  { value: 'egg', label: 'Eggs' },
  { value: 'gluten', label: 'Gluten' },
  { value: 'soy', label: 'Soy' },
  { value: 'shellfish', label: 'Shellfish' },
]

export const allergenLabel = (value: string) =>
  allergens.find((a) => a.value === value)?.label ?? value.replaceAll('_', ' ')
