export type DeviceType = 'router' | 'switch' | 'server'
export type DeviceStatus = 'online' | 'offline'
export type UserRole = 'admin' | 'viewer'

export type AuthUser = {
  id: number
  username: string
  role: UserRole
  is_active: boolean
  created_at: string
}

export type LoginCredentials = {
  username: string
  password: string
}

type TokenResponse = {
  access_token: string
  token_type: 'bearer'
  expires_in: number
}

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

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
    this.name = 'ApiError'
  }
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')

function backendUrl(path: string): URL {
  const base = API_BASE_URL || window.location.origin
  const url = new URL(path, `${base}/`)
  const expectedOrigin = new URL(base).origin
  if (url.origin !== expectedOrigin) throw new ApiError(0, 'Invalid API destination.')
  return url
}

async function requestJson<T>(
  path: string,
  init: RequestInit = {},
  accessToken?: string,
  onUnauthorized?: () => void,
): Promise<T> {
  const url = backendUrl(path)
  const headers = new Headers(init.headers)
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')

  let response: Response
  try {
    response = await fetch(url, { ...init, headers })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'Cannot connect to the NetPulse API.')
  }

  if (response.status === 401 && accessToken) onUnauthorized?.()
  if (!response.ok) {
    if (response.status === 401) throw new ApiError(401, 'Invalid username or password.')
    if (response.status === 403) throw new ApiError(403, 'You do not have permission to perform this action.')
    if (response.status === 409) {
      const body = await response.json().catch(() => null) as { detail?: string } | null
      throw new ApiError(409, body?.detail || 'A device with this ID or IP address already exists.')
    }
    if (response.status === 422) throw new ApiError(422, 'Check the submitted fields and try again.')
    throw new ApiError(response.status, 'The NetPulse API could not complete the request.')
  }
  return response.json() as Promise<T>
}

export async function login(credentials: LoginCredentials): Promise<TokenResponse> {
  return requestJson<TokenResponse>('/auth/login', {
    method: 'POST',
    body: JSON.stringify(credentials),
  })
}

export async function getCurrentUser(accessToken: string): Promise<AuthUser> {
  return requestJson<AuthUser>('/auth/me', {}, accessToken)
}

export type AuthenticatedApiClient = {
  listDevices: (signal: AbortSignal, filters?: DeviceFilters) => Promise<Device[]>
  getDeviceAnalytics: (signal: AbortSignal) => Promise<DeviceAnalytics>
  registerDevice: (device: NewDevice, signal?: AbortSignal) => Promise<Device>
  updateDeviceStatus: (deviceId: string, status: DeviceStatus, signal?: AbortSignal) => Promise<Device>
}

export function createApiClient(
  accessToken: string,
  onUnauthorized: () => void,
): AuthenticatedApiClient {
  return {
    listDevices(signal, filters) {
      const params = new URLSearchParams()
      if (filters?.search.trim()) params.set('search', filters.search.trim())
      if (filters?.status) params.set('status', filters.status)
      if (filters?.device_type) params.set('device_type', filters.device_type)
      const query = params.toString()
      return requestJson<Device[]>(query ? `/devices?${query}` : '/devices', { signal }, accessToken, onUnauthorized)
    },
    getDeviceAnalytics(signal) {
      return requestJson<DeviceAnalytics>('/analytics/devices', { signal }, accessToken, onUnauthorized)
    },
    registerDevice(device, signal) {
      return requestJson<Device>('/devices', {
        method: 'POST',
        body: JSON.stringify(device),
        signal,
      }, accessToken, onUnauthorized)
    },
    updateDeviceStatus(deviceId, status, signal) {
      return requestJson<Device>(`/devices/${encodeURIComponent(deviceId)}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
        signal,
      }, accessToken, onUnauthorized)
    },
  }
}
