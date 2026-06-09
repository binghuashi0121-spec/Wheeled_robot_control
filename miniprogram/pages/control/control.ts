import { bleManager, BleDevice } from '../../utils/ble'

type RobotTelemetry = {
  batteryPercent: number
  voltage: number
  capacity: number
  speed: number
}

const commandMap: Record<string, string> = {
  forward: '',
  backward: '',
  left: '',
  right: '',
  lift: '',
  crouch: '',
  stop: '',
}

const t = (codes: number[]) => String.fromCharCode(...codes)

const text = {
  ready: t([31995, 32479, 23601, 32490]),
  disconnected: t([26410, 36830, 25509]),
  connected: t([24050, 36830, 25509]),
  bleConnect: t([34013, 29273, 36830, 25509]),
  bleIdle: t([28857, 20987, 24320, 22987, 25628, 32034, 38468, 36817, 30340, 32, 82, 87, 76, 32, 35774, 22791, 12290]),
  scanTitle: t([25628, 32034, 35774, 22791]),
  scanning: t([27491, 22312, 25628, 32034, 38468, 36817, 34013, 29273, 35774, 22791, 65292, 35831, 20445, 25345, 26426, 22120, 20154, 36890, 30005, 12290]),
  selectDevice: t([36873, 25321, 35774, 22791]),
  chooseRobot: t([35831, 36873, 25321, 35201, 36830, 25509, 30340, 26426, 22120, 20154, 12290]),
  noDevice: t([26410, 21457, 29616, 32, 82, 87, 76, 32, 35774, 22791, 65292, 21487, 32487, 32493, 31561, 24453, 25110, 37325, 26032, 25628, 32034, 12290]),
  bleUnavailable: t([34013, 29273, 19981, 21487, 29992]),
  bleUnavailableTip: t([35831, 30830, 35748, 25163, 26426, 34013, 29273, 24050, 25171, 24320, 65292, 24182, 20801, 35768, 23567, 31243, 24207, 20351, 29992, 34013, 29273, 12290]),
  connecting: t([36830, 25509, 20013]),
  connectSuccess: t([36830, 25509, 25104, 21151]),
  connectFail: t([36830, 25509, 22833, 36133]),
  connectFailTip: t([36830, 25509, 22833, 36133, 65292, 35831, 38752, 36817, 26426, 22120, 20154, 21518, 37325, 35797, 12290]),
  disconnectedToast: t([24050, 26029, 24320, 36830, 25509]),
  disconnectFail: t([26029, 24320, 22833, 36133]),
  commandSent: t([25351, 20196, 24050, 21457, 36865]),
}

const defaultTelemetry: RobotTelemetry = {
  batteryPercent: 76,
  voltage: 23.4,
  capacity: 15.1,
  speed: 0,
}

Component({
  data: {
    deviceName: 'RWL-01',
    systemStatus: text.ready,
    connectionState: text.disconnected,
    targetSpeedText: '0.5',
    speedText: '0.0',
    batteryPercentText: '76%',
    batteryAngle: 274,
    voltageText: '23.4V',
    capacityText: '15.1Ah',
    isConnected: false,
    bluetoothDevices: [] as BleDevice[],
    bleModalVisible: false,
    bleModalTitle: text.bleConnect,
    bleModalState: 'idle',
    bleMessage: text.bleIdle,
  },

  lifetimes: {
    attached() {
      this.loadTargetSpeed()
      this.updateTelemetry(defaultTelemetry)

      bleManager.onStateChange(state => {
        this.setData({
          isConnected: state.connected,
          connectionState: state.connected ? text.connected : text.disconnected,
        })
      })
    },
  },

  pageLifetimes: {
    show() {
      this.loadTargetSpeed()
      this.loadTelemetrySnapshot()
    },
  },

  methods: {
    noop() {},

    goHome() {
      wx.redirectTo({ url: '/pages/index/index' })
    },

    goControl() {},

    goSettings() {
      wx.redirectTo({ url: '/pages/settings/settings' })
    },

    goRobotDetail() {
      wx.navigateTo({ url: '/pages/robot-detail/robot-detail' })
    },

    loadTargetSpeed() {
      const savedConfig = wx.getStorageSync('robotConfig') as { speedLimit?: number } | ''
      const speedLimit = savedConfig && savedConfig.speedLimit ? Number(savedConfig.speedLimit) : 50
      this.setData({ targetSpeedText: (speedLimit / 100).toFixed(1) })
    },

    loadTelemetrySnapshot() {
      const savedTelemetry = wx.getStorageSync('robotTelemetry') as Partial<RobotTelemetry> | ''
      if (savedTelemetry) {
        this.updateTelemetry(savedTelemetry)
      }
    },

    updateTelemetry(nextTelemetry: Partial<RobotTelemetry>) {
      const telemetry = { ...defaultTelemetry, ...nextTelemetry }
      const batteryPercent = Math.max(0, Math.min(100, Number(telemetry.batteryPercent) || 0))

      this.setData({
        speedText: Number(telemetry.speed || 0).toFixed(1),
        batteryPercentText: `${batteryPercent.toFixed(0)}%`,
        batteryAngle: Math.round(batteryPercent * 3.6),
        voltageText: `${Number(telemetry.voltage || 0).toFixed(1)}V`,
        capacityText: `${Number(telemetry.capacity || 0).toFixed(1)}Ah`,
      })
    },

    openBleDialog() {
      this.setData({
        bleModalVisible: true,
        bleModalTitle: text.bleConnect,
        bleModalState: 'idle',
        bleMessage: text.bleIdle,
      })
    },

    closeBleDialog() {
      this.setData({ bleModalVisible: false })
    },

    startBleScan() {
      this.setData({
        bleModalTitle: text.scanTitle,
        bleModalState: 'scanning',
        bleMessage: text.scanning,
        bluetoothDevices: [],
      })

      bleManager.startScan(devices => {
        this.setData({
          bluetoothDevices: devices,
          bleModalTitle: text.selectDevice,
          bleModalState: 'devices',
          bleMessage: devices.length ? text.chooseRobot : text.noDevice,
        })
      }).catch((error: Error) => {
        this.setData({
          bleModalTitle: text.bleUnavailable,
          bleModalState: 'adapterOff',
          bleMessage: error.message || text.bleUnavailableTip,
        })
      })
    },

    selectBleDevice(event: WechatMiniprogram.TouchEvent) {
      const deviceId = String(event.currentTarget.dataset.deviceid || '')
      const device = this.data.bluetoothDevices.find(item => item.deviceId === deviceId)
      if (!device) {
        return
      }

      this.setData({
        bleModalTitle: text.connecting,
        bleModalState: 'connecting',
        bleMessage: `${text.connecting} ${device.name}...`,
      })

      bleManager.connectDevice(device).then(() => {
        this.setData({
          bleModalTitle: text.connectSuccess,
          bleModalState: 'success',
          bleMessage: `${device.name} ${text.connected}。`,
        })
      }).catch((error: Error) => {
        this.setData({
          bleModalTitle: text.connectFail,
          bleModalState: 'failed',
          bleMessage: error.message || text.connectFailTip,
        })
      })
    },

    disconnectBle() {
      bleManager.disconnectDevice().then(() => {
        wx.showToast({ title: text.disconnectedToast, icon: 'none' })
      }).catch((error: Error) => {
        wx.showToast({ title: error.message || text.disconnectFail, icon: 'none' })
      })
    },

    sendControl(event: WechatMiniprogram.TouchEvent) {
      const commandKey = String(event.currentTarget.dataset.command || '')
      const command = commandMap[commandKey] || ''

      bleManager.writeCommand(command).then(() => {
        wx.showToast({ title: text.commandSent, icon: 'success' })
      }).catch((error: Error) => {
        wx.showToast({ title: error.message, icon: 'none' })
      })
    },
  },
})
