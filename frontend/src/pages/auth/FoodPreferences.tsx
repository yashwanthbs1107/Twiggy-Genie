import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import AuthLayout from '../../components/auth/AuthLayout'
import AllergyPicker from '../../components/food/AllergyPicker'
import FormMessage from '../../components/ui/FormMessage'
import { apiErrorMessage } from '../../services/api'
import { cities, diets } from '../../services/foodOptions'
import { saveUser } from '../../services/user'

export default function FoodPreferences() {
  const navigate = useNavigate()

  const [city, setCity] = useState('')
  const [diet, setDiet] = useState('')
  const [allergens, setAllergens] = useState<string[]>([])
  const [allergyConfirmed, setAllergyConfirmed] = useState(false)
  const [budget, setBudget] = useState('')

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function save(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    setError('')

    try {
      await saveUser({ city, diet, allergens, budget: budget ? Number(budget) : null })
      navigate('/welcome', { replace: true })
    } catch (err) {
      setError(apiErrorMessage(err, "We couldn't save your preferences. Please try again."))
      setLoading(false)
    }
  }

  return (
    <AuthLayout title="What do you like to eat?" subtitle="We only show dishes that fit. You can change this any time.">
      <form className="form" onSubmit={save}>
        <label className="field">
          <span>Your city</span>
          <select className="input" value={city} onChange={(e) => setCity(e.target.value)} required>
            <option value="" disabled>Choose your city</option>
            {cities.map((c) => <option key={c}>{c}</option>)}
          </select>
        </label>

        <fieldset className="field">
          <legend>Your diet</legend>
          <div className="diet-grid">
            {diets.map((option) => (
              <label key={option.value} className="diet-option">
                <input
                  type="radio"
                  name="diet"
                  value={option.value}
                  checked={diet === option.value}
                  onChange={() => setDiet(option.value)}
                  required
                />
                <strong>{option.label}</strong>
                <small>{option.description}</small>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="field">
          <legend>Allergies</legend>
          <AllergyPicker value={allergens} onChange={setAllergens} />
          <label className="checkbox">
            <input
              type="checkbox"
              checked={allergyConfirmed}
              onChange={(e) => setAllergyConfirmed(e.target.checked)}
              required
            />
            {allergens.length > 0 ? 'This list of my allergies is complete.' : "I don't have any food allergies."}
          </label>
        </fieldset>

        <label className="field">
          <span>Budget per order in ₹ (optional)</span>
          <input
            className="input"
            type="number"
            min="1"
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
            placeholder="e.g. 300"
          />
        </label>

        <FormMessage message={error} type="error" />

        <button className="button primary wide" type="submit" disabled={loading}>
          {loading ? 'Saving...' : 'Save and continue'}
        </button>
        <button
          type="button"
          className="link-button"
          disabled={loading}
          onClick={() => navigate('/home', { replace: true })}
        >
          Skip for now
        </button>
      </form>
    </AuthLayout>
  )
}
