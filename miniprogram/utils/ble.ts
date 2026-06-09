export type BleDevice = {
  deviceId: string
  name: string
  RSSI: number
}

export type BleState = {
  connected: boolean
  deviceId: string
  name: string
}

type DeviceFoundHandler = (devices: BleDevice[]) => void
type StateListener = (state: BleState) => void

const BLE_CONFIG = {
  deviceNamePrefix: 'RWL',
  serviceUuid: '',
  writeCharacteristicUuid: '',
  notifyCharacteristicUuid: '',
}

const emptyState: BleState = {
  connected: false,
  deviceId: '',
  name: '',
}

const toMessage = (error: { errMsg?: string }) => error.errMsg || '蓝牙操作失败'

const normalizeDevice = (device: WechatMiniprogram.BlueToothDevice): BleDevice => ({
  deviceId: device.deviceId,
  name: device.name || device.localName || '未命名设备',
  RSSI: typeof device.RSSI === 'number' ? device.RSSI : 0,
})

class BleManager {
  private devices = new Map<string, BleDevice>()

  private state: BleState = emptyState

  private stateListeners: StateListener[] = []

  getState() {
    return this.state
  }

  onStateChange(listener: StateListener) {
    this.stateListeners.push(listener)
    listener(this.state)
  }

  private setState(nextState: BleState) {
    this.state = nextState
    this.stateListeners.forEach(listener => listener(this.state))
  }

  openAdapter() {
    return new Promise<void>((resolve, reject) => {
      wx.openBluetoothAdapter({
        success: () => resolve(),
        fail: error => reject(new Error(toMessage(error))),
      })
    })
  }

  stopScan() {
    wx.stopBluetoothDevicesDiscovery()
  }

  startScan(onFound: DeviceFoundHandler) {
    this.devices.clear()
    return new Promise<void>((resolve, reject) => {
      this.openAdapter()
        .then(() => {
          const offBluetoothDeviceFound = (wx as any).offBluetoothDeviceFound
          if (typeof offBluetoothDeviceFound === 'function') {
            offBluetoothDeviceFound()
          }

          wx.onBluetoothDeviceFound(result => {
            result.devices.forEach(rawDevice => {
              const device = normalizeDevice(rawDevice)
              const matchesRobot = device.name.includes(BLE_CONFIG.deviceNamePrefix)
                || BLE_CONFIG.deviceNamePrefix === ''
              if (matchesRobot) {
                this.devices.set(device.deviceId, device)
              }
            })
            onFound(Array.from(this.devices.values()))
          })

          wx.startBluetoothDevicesDiscovery({
            allowDuplicatesKey: false,
            success: () => resolve(),
            fail: error => reject(new Error(toMessage(error))),
          })
        })
        .catch(reject)
    })
  }

  getDiscoveredDevices() {
    return Array.from(this.devices.values())
  }

  connectDevice(device: BleDevice) {
    return new Promise<BleState>((resolve, reject) => {
      wx.createBLEConnection({
        deviceId: device.deviceId,
        timeout: 12000,
        success: () => {
          this.stopScan()
          const nextState = {
            connected: true,
            deviceId: device.deviceId,
            name: device.name,
          }
          this.setState(nextState)
          resolve(nextState)
        },
        fail: error => reject(new Error(toMessage(error))),
      })
    })
  }

  disconnectDevice() {
    if (!this.state.deviceId) {
      this.setState(emptyState)
      return Promise.resolve()
    }

    return new Promise<void>((resolve, reject) => {
      wx.closeBLEConnection({
        deviceId: this.state.deviceId,
        success: () => {
          this.setState(emptyState)
          resolve()
        },
        fail: error => reject(new Error(toMessage(error))),
      })
    })
  }

  writeCommand(command: string) {
    if (!this.state.connected || !this.state.deviceId) {
      return Promise.reject(new Error('蓝牙未连接'))
    }

    if (!BLE_CONFIG.serviceUuid || !BLE_CONFIG.writeCharacteristicUuid || !command) {
      return Promise.reject(new Error('缺少蓝牙协议参数'))
    }

    const bytes = command.match(/.{1,2}/g) || []
    const buffer = new ArrayBuffer(bytes.length)
    const dataView = new DataView(buffer)
    bytes.forEach((byte, index) => {
      dataView.setUint8(index, parseInt(byte, 16))
    })

    return new Promise<void>((resolve, reject) => {
      wx.writeBLECharacteristicValue({
        deviceId: this.state.deviceId,
        serviceId: BLE_CONFIG.serviceUuid,
        characteristicId: BLE_CONFIG.writeCharacteristicUuid,
        value: buffer,
        success: () => resolve(),
        fail: error => reject(new Error(toMessage(error))),
      })
    })
  }
}

export const bleManager = new BleManager()
