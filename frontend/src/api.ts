export type DeviceType = 'router' | 'switch' | 'server'
export type DeviceStatus = 'online' | 'offline'

export type Device = {
  device_id: string
  name: string
  device_type: DeviceType
  ip_address: string
  status: DeviceStatus
}

export type NewDevice = Omit<Device, 'status'>

export type DeviceFilters = {
  search: string
  status: DeviceStatus | ''
  device_type: DeviceType | ''
}

export type AnalyticsAlert = {
  alert_id: number
  device_id: string
  device_name: string | null
  device_type: DeviceType | null
  message: string
  timestamp: string
}

export type DeviceTypeAnalytics = {
  device_type: DeviceType
  total_count: number
  online_count: number
  offline_count: number
}

export type DeviceAlertAnalytics = {
  device_id: string
  device_name: string
  device_type: DeviceType
  alert_count: number
  latest_alert: AnalyticsAlert | null
}

export type DeviceAnalytics = {
  total_devices: number
  online_devices: number
  offline_devices: number
  total_alerts: number
  repeated_alert_device_count: number
  devices_by_type: DeviceTypeAnalytics[]
  alert_counts_by_device: DeviceAlertAnalytics[]
  repeated_alert_devices: DeviceAlertAnalytics[]
  latest_alerts: AnalyticsAlert[]
}

export async function getDeviceAnalytics(signal: AbortSignal): Promise<DeviceAnalytics> {
  const response = await fetch('/analytics/devices', { signal })
  if (!response.ok) throw new Error('Unable to load device analytics')
  return response.json() as Promise<DeviceAnalytics>
}

export async function listDevices(signal: AbortSignal, filters?: DeviceFilters): Promise<Device[]> {
  const params = new URLSearchParams()
  if (filters?.search.trim()) params.set('search', filters.search.trim())
  if (filters?.status) params.set('status', filters.status)
  if (filters?.device_type) params.set('device_type', filters.device_type)
  const query = params.toString()
  const response = await fetch(query ? `/devices?${query}` : '/devices', { signal })
  if (!response.ok) throw new Error('Unable to load devices')
  const devices: Device[] = await response.json()
  if (!Array.isArray(devices)) throw new Error('Invalid device list')
  return devices
}

export async function registerDevice(device: NewDevice): Promise<Device> {
  const response = await fetch('/devices', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(device),
  })
  if (!response.ok) {
    if (response.status === 409) {
      const body = await response.json().catch(() => null) as { detail?: string } | null
      throw new Error(body?.detail || 'A device with this ID or IP address already exists.')
    }
    if (response.status === 422) throw new Error('Check the device details and try again.')
    throw new Error('Could not register the device. Please try again.')
  }
  return response.json() as Promise<Device>
}