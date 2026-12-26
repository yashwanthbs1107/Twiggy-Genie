import { useState } from 'react'
import AllergyPicker from '../components/food/AllergyPicker'
import type { TabProps } from '../components/layout/tabs'
import { useFeedback } from '../components/ui/feedback'
import FormMessage from '../components/ui/FormMessage'
import { LoadError } from '../components/ui/PageMessage'
import { apiErrorMessage } from '../services/api'
import { allergenLabel, cities, diets } from '../services/foodOptions'
import { saveUser, useUser } from '../services/user'
import type { User } from '../types'

export default function Profile({ active }: TabProps) {
  const { confirm, toast } = useFeedback()
  const { data: user, error: loadError, refetch } = useUser(active)
  // Only what was changed here, so newer values from the server still show up.
  const [edits, setEdits] = useState<Partial<User>>({})
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  if (loadError && !user) {
    return <div className="container page"><LoadError error={loadError} what="your profile" retry={refetch} /></div>
  }

  if (!user) {
    return (
      <div className="container page narrow">
        <h1>Your profile</h1>
        <div className="skeleton panel-skeleton" role="status" aria-label="Loading your profile" />
      </div>
    )
  }

  const saved = user
  const form = { ...saved, ...edits }
  const edit = (change: Partial<User>) => setEdits({ ...edits, ...change })
  const changed = Object.keys(edits).length > 0

  async function save(e: React.FormEvent) {
    e.preventDefault()
    setError('')

    const removed = (saved.allergens ?? []).filter((a) => !(form.allergens ?? []).includes(a))
    if (removed.length > 0) {
      const names = removed.map((a) => allergenLabel(a).toLowerCase()).join(', ')
      const agreed = await confirm({
        title: 'Remove these allergies?',
        message: `Genie and the menus will start showing dishes that contain: ${names}.`,
        confirmLabel: 'Yes, remove',
        cancelLabel: 'Go back',
        danger: true,
      })
      if (!agreed) return
    }

    setSaving(true)
    try {
      await saveUser(edits)
      setEdits({})
      toast('Profile saved')
    } catch (e) {
      setError(apiErrorMessage(e, "We couldn't save your profile. Please try again."))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="container page narrow">
      <h1>Your profile</h1>
      <form className="panel form" onSubmit={save}>
        <div className="form-row">
          <label className="field">
            <span>Name</span>
            <input className="input" value={form.name ?? ''} autoComplete="name" required onChange={(e) => edit({ name: e.target.value })} />
          </label>
          <label className="field">
            <span>Email</span>
            <input className="input" value={form.email ?? ''} disabled />
          </label>
        </div>

        <div className="form-row">
          <label className="field">
            <span>City</span>
            <select className="input" value={form.city ?? ''} onChange={(e) => edit({ city: e.target.value })}>
              {!form.city && <option value="">Choose your city</option>}
              {form.city && !cities.includes(form.city) && <option>{form.city}</option>}
              {cities.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <label className="field">
            <span>Delivery address</span>
            <input
              className="input"
              value={form.address ?? ''}
              autoComplete="street-address"
              placeholder="House, street and area"
              onChange={(e) => edit({ address: e.target.value })}
            />
          </label>
        </div>

        <div className="form-row">
          <label className="field">
            <span>Diet</span>
            <select className="input" value={form.diet ?? ''} onChange={(e) => edit({ diet: e.target.value })}>
              {!form.diet && <option value="">Choose your diet</option>}
              {diets.map((d) => <option key={d.value} value={d.value}>{d.label}</option>)}
            </select>
          </label>
          <label className="field">
            <span>Budget per order (₹)</span>
            <input
              className="input"
              type="number"
              min="1"
              placeholder="No limit"
              value={form.budget ?? ''}
              onChange={(e) => edit({ budget: Number(e.target.value) || null })}
            />
          </label>
        </div>

        <fieldset className="field">
          <legend>Allergies</legend>
          <p className="muted">Dishes with these are never shown, and Genie can't add them to your cart.</p>
          <AllergyPicker value={form.allergens ?? []} onChange={(allergens) => edit({ allergens })} />
        </fieldset>

        <FormMessage message={error} type="error" />

        <div className="form-actions">
          {changed && (
            <button type="button" className="button secondary" onClick={() => setEdits({})} disabled={saving}>
              Discard changes
            </button>
          )}
          <button type="submit" className="button primary" disabled={saving || !changed}>
            {saving ? 'Saving...' : 'Save profile'}
          </button>
        </div>
      </form>
    </div>
  )
}
