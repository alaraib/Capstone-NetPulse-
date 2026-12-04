import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { ApiError, type AuthenticatedApiClient, type DeviceType } from './api'

type Props = {
  api: AuthenticatedApiClient
  onClose: () => void
  onSuccess: (name: string) => void
}

const ipv4Pattern = '(25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])(\\.(25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])){3}'

export default function DeviceForm({ api, onClose, onSuccess }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const requestController = useRef<AbortController | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    dialogRef.current?.showModal()
    return () => requestController.current?.abort()
  }, [])

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return
    const form = new FormData(event.currentTarget)
    const device = {
      device_id: String(form.get('device_id')).trim(),
      name: String(form.get('name')).trim(),
      device_type: form.get('device_type') as DeviceType,
      ip_address: String(form.get('ip_address')).trim(),
    }
    if (!device.device_id || !device.name) {
      setError('Device ID and name are required.')
      return
    }
    setError('')
    setSubmitting(true)
    const controller = new AbortController()
    requestController.current = controller
    try {
      await api.registerDevice(device, controller.signal)
      if (!controller.signal.aborted) onSuccess(device.name)
    } catch (failure) {
      if (controller.signal.aborted) return
      if (failure instanceof ApiError && failure.status === 403) {
        setError('Your account does not have permission to register devices.')
      } else if (failure instanceof ApiError && failure.status === 409) {
        setError(failure.message)
      } else if (failure instanceof ApiError && failure.status === 422) {
        setError(failure.message)
      } else {
        setError('Could not register the device. Check your connection and try again.')
      }
    } finally {
      if (!controller.signal.aborted) {
        setSubmitting(false)
        requestController.current = null
      }
    }
  }

  return (
    <dialog ref={dialogRef} className="device-dialog" aria-labelledby="form-title" onCancel={(event) => { event.preventDefault(); if (!submitting) onClose() }}>
      <div className="dialog-heading">
        <div><div className="section-label">DEVICE REGISTRATION</div><h2 id="form-title">Add device</h2></div>
        <button type="button" className="icon-button" onClick={onClose} disabled={submitting} aria-label="Close form" title="Close"><X size={19} /></button>
      </div>
      <form onSubmit={handleSubmit}>
        <label>Device ID<input name="device_id" required minLength={2} maxLength={32} pattern="(?=.*[A-Za-z])(?=.*[0-9])[A-Za-z0-9]+" title="Include at least one letter and one number; use letters and numbers only" autoFocus placeholder="e.g. RTR106" /></label>
        <label>Device name<input name="name" required minLength={1} maxLength={100} placeholder="e.g. Chennai-Edge-Router" /></label>
        <label>Device type<select name="device_type" defaultValue="router" required><option value="router">Router</option><option value="switch">Switch</option><option value="server">Server</option></select></label>
        <label>IP address<input name="ip_address" required inputMode="decimal" pattern={ipv4Pattern} title="Enter a valid IPv4 address" placeholder="e.g. 192.168.80.10" /></label>
        {error && <div className="form-error" role="alert">{error}</div>}
        <div className="form-actions"><button type="button" className="refresh-button" onClick={onClose} disabled={submitting}>Cancel</button><button type="submit" className="primary-button" disabled={submitting}>{submitting ? 'Adding...' : 'Add device'}</button></div>
      </form>
    </dialog>
  )
}