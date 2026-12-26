import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ArrowRight, MapPin, Search, SearchX, SlidersHorizontal, X } from 'lucide-react'
import RestaurantCard from '../components/food/RestaurantCard'
import type { TabProps } from '../components/layout/tabs'
import { useFeedback } from '../components/ui/feedback'
import PageMessage, { LoadError } from '../components/ui/PageMessage'
import api, { apiErrorMessage } from '../services/api'
import { cuisinePhoto, cuisines } from '../services/foodImages'
import { cities } from '../services/foodOptions'
import { plural } from '../services/format'
import { saveUser, useUser } from '../services/user'
import type { Restaurant } from '../types'

const filterOptions = [
  { label: 'Rated 4.0+', params: { min_rating: 4 } },
  { label: 'Under 40 min', params: { max_eta_minutes: 40 } },
  { label: 'Dishes under ₹200', params: { max_price: 200 } },
  { label: 'Veg dishes', params: { veg_only: true } },
]

export default function Home({ active }: TabProps) {
  const { toast } = useFeedback()
  const user = useUser(active)
  const [text, setText] = useState('')
  const [search, setSearch] = useState('')
  const [cuisine, setCuisine] = useState('')
  const [filters, setFilters] = useState<string[]>([])

  // Search once typing pauses.
  useEffect(() => {
    const timer = setTimeout(() => setSearch(text.trim()), 300)
    return () => clearTimeout(timer)
  }, [text])

  const city = user.data?.city
  const ready = Boolean(city && user.data?.diet)
  const params = Object.assign(
    { city, limit: 30 },
    search && { query: search },
    cuisine && { cuisine },
    ...filterOptions.filter((f) => filters.includes(f.label)).map((f) => f.params),
  )
  const results = useQuery({
    queryKey: ['restaurants', params],
    queryFn: async () =>
      (await api.get<{ restaurants: Restaurant[]; query?: string | null }>('/restaurants/', { params })).data,
    enabled: active && ready,
    placeholderData: keepPreviousData,
    staleTime: 60 * 1000,
  })

  // Leave out places with nothing that fits the person's diet, allergies and filters.
  const restaurants = results.data?.restaurants.filter((r) => r.sample_dishes?.length)
  // The search with its spelling corrected, unless it only differs in capitals.
  const corrected = results.data?.query
  const searched = corrected && corrected !== search.toLowerCase() ? corrected : search
  const narrowed = Boolean(search || cuisine || filters.length)

  async function changeCity(next: string) {
    try {
      await saveUser({ city: next })
    } catch (error) {
      toast(apiErrorMessage(error, "We couldn't change your city. Please try again."), 'error')
    }
  }

  const toggleFilter = (label: string) =>
    setFilters(filters.includes(label) ? filters.filter((f) => f !== label) : [...filters, label])

  function clearAll() {
    setText('')
    setSearch('')
    setCuisine('')
    setFilters([])
  }

  if (user.error && !user.data) {
    return <div className="container page"><LoadError error={user.error} what="this page" retry={user.refetch} /></div>
  }

  if (user.data && !ready) {
    return (
      <div className="container page">
        <PageMessage
          icon={SlidersHorizontal}
          title="First, tell us what you eat"
          action={<Link to="/preferences" className="button primary">Set my preferences</Link>}
        >
          We need your city and diet to show restaurants and dishes that suit you.
        </PageMessage>
      </div>
    )
  }

  return (
    <>
      <section className="hero">
        <img src="/food/hero.jpg" alt="" className="hero-photo" width={1800} height={1200} />
        <div className="container hero-content">
          <h1>Good food, picked for you</h1>
          <p>Every dish here fits your diet and leaves out your allergies.</p>
          <form className="search-bar" role="search" onSubmit={(e) => { e.preventDefault(); setSearch(text.trim()) }}>
            <label className="search-city">
              <MapPin size={19} />
              <select value={city ?? ''} aria-label="City" onChange={(e) => changeCity(e.target.value)}>
                {city && !cities.includes(city) && <option>{city}</option>}
                {!city && <option value="">City</option>}
                {cities.map((c) => <option key={c}>{c}</option>)}
              </select>
            </label>
            <label className="search-text">
              <Search size={19} />
              <input
                type="search"
                value={text}
                aria-label="Search"
                placeholder="Search for a restaurant, cuisine or dish"
                onChange={(e) => setText(e.target.value)}
              />
            </label>
          </form>
        </div>
      </section>

      <div className="container page">
        {!search && (
          <section aria-labelledby="cuisines-title">
            <h2 id="cuisines-title">What are you in the mood for?</h2>
            <div className="cuisines">
              {cuisines.map((name) => (
                <button
                  key={name}
                  type="button"
                  className="cuisine"
                  aria-pressed={cuisine === name}
                  onClick={() => setCuisine(cuisine === name ? '' : name)}
                >
                  <img src={cuisinePhoto(name)} alt="" width={800} height={540} />
                  {name}
                </button>
              ))}
            </div>
          </section>
        )}

        {!narrowed && (
          <Link to="/chat" className="genie-banner">
            <span>
              <strong>Can't decide?</strong> Tell Genie what you're craving and get a suggestion that
              fits your budget.
            </span>
            <span className="genie-banner-action">Ask Genie <ArrowRight size={18} /></span>
          </Link>
        )}

        <section aria-labelledby="results-title">
          <h2 id="results-title" aria-live="polite">
            {narrowed && results.isPlaceholderData ? 'Searching...' : restaurants && narrowed
              ? `${plural(restaurants.length, cuisine ? `${cuisine} restaurant` : 'restaurant')}${search && ` for “${searched}”`}`
              : `Restaurants in ${city ?? 'your city'}`}
          </h2>

          <div className="chips filters">
            {filterOptions.map(({ label }) => (
              <button
                key={label}
                type="button"
                className="chip"
                aria-pressed={filters.includes(label)}
                onClick={() => toggleFilter(label)}
              >
                {label}
                {filters.includes(label) && <X size={15} />}
              </button>
            ))}
            {narrowed && <button type="button" className="link-button" onClick={clearAll}>Clear all</button>}
          </div>

          {results.error && !results.data ? (
            <LoadError error={results.error} what="restaurants" retry={results.refetch} />
          ) : !restaurants ? (
            <div className="restaurant-grid" role="status" aria-label="Loading restaurants">
              {Array.from({ length: 6 }, (_, i) => <div key={i} className="skeleton restaurant-skeleton" />)}
            </div>
          ) : restaurants.length === 0 ? (
            <PageMessage
              icon={SearchX}
              title="Nothing matches that"
              action={narrowed && <button type="button" className="button secondary" onClick={clearAll}>Clear search and filters</button>}
            >
              We only show dishes that fit your diet and allergies. Try a different dish or cuisine, or <Link to="/chat" className="text-link">ask Genie</Link> for ideas.
            </PageMessage>
          ) : (
            <div className="restaurant-grid" aria-busy={results.isPlaceholderData}>
              {restaurants.map((r) => <RestaurantCard key={r.id} restaurant={r} />)}
            </div>
          )}
        </section>
      </div>
    </>
  )
}
