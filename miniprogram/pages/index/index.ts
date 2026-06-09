import { bleManager, BleDevice } from '../../utils/ble'

declare const setTimeout: (handler: () => void, timeout?: number) => number

type RobotTelemetry = {
  batteryPercent: number
  voltage: number
  capacity: number
  speed: number
  roll: number
  pitch: number
  yaw: number
}

const t = (codes: number[]) => String.fromCharCode(...codes)

const text = {
  bleDisconnected: t([34013, 29273, 26410, 36830, 25509]),
  tapBleConnect: t([28857, 20987, 34013, 29273, 36830, 25509]),
  disconnected: t([26410, 36830, 25509]),
  connected: t([24050, 36830, 25509]),
  ready: t([31995, 32479, 23601, 32490]),
  bleConnect: t([34013, 29273, 36830, 25509]),
  pendingScan: t([24453, 25195, 25551]),
  bleIdle: t([28857, 20987, 24320, 22987, 25628, 32034, 38468, 36817, 30340, 32, 82, 87, 76, 32, 35774, 22791, 12290]),
  scanTitle: t([25628, 32034, 35774, 22791]),
  scanning: t([25628, 32034, 20013]),
  scanningTip: t([27491, 22312, 25628, 32034, 38468, 36817, 34013, 29273, 35774, 22791, 65292, 35831, 20445, 25345, 26426, 22120, 20154, 36890, 30005, 12290]),
  selectDevice: t([36873, 25321, 35774, 22791]),
  foundDevice: t([21457, 29616, 35774, 22791]),
  keepListening: t([32487, 32493, 30417, 21548]),
  chooseRobot: t([35831, 36873, 25321, 35201, 36830, 25509, 30340, 26426, 22120, 20154, 12290]),
  noDevice: t([26410, 21457, 29616, 32, 82, 87, 76, 32, 35774, 22791, 65292, 21487, 32487, 32493, 31561, 24453, 25110, 37325, 26032, 25628, 32034, 12290]),
  bleUnavailable: t([34013, 29273, 19981, 21487, 29992]),
  bleUnavailableTip: t([35831, 30830, 35748, 25163, 26426, 34013, 29273, 24050, 25171, 24320, 65292, 24182, 20801, 35768, 23567, 31243, 24207, 20351, 29992, 34013, 29273, 12290]),
  connecting: t([36830, 25509, 20013]),
  connectSuccess: t([36830, 25509, 25104, 21151]),
  connectedDone: t([36830, 25509, 23436, 25104]),
  connectFail: t([36830, 25509, 22833, 36133]),
  retryNeeded: t([38656, 35201, 37325, 35797]),
  connectFailTip: t([36830, 25509, 22833, 36133, 65292, 35831, 38752, 36817, 26426, 22120, 20154, 21518, 37325, 35797, 12290]),
  disconnectTitle: t([26029, 24320, 36830, 25509]),
  disconnecting: t([27491, 22312, 26029, 24320]),
  disconnectingTip: t([27491, 22312, 26029, 24320, 24403, 21069, 34013, 29273, 36830, 25509, 46, 46, 46]),
  disconnectedDone: t([24050, 26029, 24320]),
  disconnectedTip: t([34013, 29273, 36830, 25509, 24050, 26029, 24320, 12290]),
  disconnectFail: t([26029, 24320, 22833, 36133]),
  disconnectFailTip: t([26029, 24320, 22833, 36133, 12290]),
}

const defaultTelemetry: RobotTelemetry = {
  batteryPercent: 76,
  voltage: 23.4,
  capacity: 15.1,
  speed: 0,
  roll: 1.2,
  pitch: -0.8,
  yaw: 3.6,
}

Component({
  data: {
    deviceName: 'RWL-01',
    systemStatus: text.bleDisconnected,
    connectionText: text.tapBleConnect,
    connectionState: text.disconnected,
    targetSpeedText: '0.5',
    pageLeaving: false,
    isConnected: false,
    bluetoothDevices: [] as BleDevice[],
    bleModalVisible: false,
    bleModalTitle: text.bleConnect,
    bleModalState: 'idle',
    bleStateText: text.pendingScan,
    bleMessage: text.bleIdle,
    batteryPercentText: '76%',
    batteryAngle: 274,
    voltageText: '23.4V',
    capacityText: '15.1Ah',
    speedText: '0.0',
    poseRollText: '横滚 1.2°',
    posePitchText: '俯仰 -0.8°',
    poseYawText: '偏航 3.6°',
  },

  lifetimes: {
    attached() {
      this.loadTargetSpeed()
      this.updateTelemetry(defaultTelemetry)

      bleManager.onStateChange(state => {
        this.setData({
          isConnected: state.connected,
          connectionText: state.connected ? state.name : text.tapBleConnect,
          connectionState: state.connected ? text.connected : text.disconnected,
          systemStatus: state.connected ? text.ready : text.bleDisconnected,
        })
      })
    },
  },

  pageLifetimes: {
    show() {
      this.loadTargetSpeed()
      this.setData({ pageLeaving: false })
      this.loadTelemetrySnapshot()
    },
  },

  methods: {
    noop() {},

    goHome() {},

    goControl() {
      this.navigateWithMotion('/pages/control/control')
    },

    goSettings() {
      this.navigateWithMotion('/pages/settings/settings')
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
        batteryPercentText: `${batteryPercent.toFixed(0)}%`,
        batteryAngle: Math.round(batteryPercent * 3.6),
        voltageText: `${Number(telemetry.voltage || 0).toFixed(1)}V`,
        capacityText: `${Number(telemetry.capacity || 0).toFixed(1)}Ah`,
        speedText: Number(telemetry.speed || 0).toFixed(1),
        poseRollText: `横滚 ${Number(telemetry.roll || 0).toFixed(1)}°`,
        posePitchText: `俯仰 ${Number(telemetry.pitch || 0).toFixed(1)}°`,
        poseYawText: `偏航 ${Number(telemetry.yaw || 0).toFixed(1)}°`,
      })
    },

    navigateWithMotion(url: string) {
      this.setData({ pageLeaving: true })
      setTimeout(() => {
        wx.redirectTo({ url })
      }, 150)
    },

    openBleDialog() {
      this.setData({
        bleModalVisible: true,
        bleModalTitle: text.bleConnect,
        bleModalState: 'idle',
        bleStateText: text.pendingScan,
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
        bleStateText: text.scanning,
        bleMessage: text.scanningTip,
        bluetoothDevices: [],
      })

      bleManager.startScan(devices => {
        this.setData({
          bluetoothDevices: devices,
          bleModalTitle: text.selectDevice,
          bleModalState: 'devices',
          bleStateText: devices.length ? text.foundDevice : text.keepListening,
          bleMessage: devices.length ? text.chooseRobot : text.noDevice,
        })
      }).catch((error: Error) => {
        this.setData({
          bleModalTitle: text.bleUnavailable,
          bleModalState: 'adapterOff',
          bleStateText: text.bleUnavailable,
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
        bleStateText: text.connecting,
        bleMessage: `${text.connecting} ${device.name}...`,
      })

      bleManager.connectDevice(device).then(() => {
        this.setData({
          bleModalTitle: text.connectSuccess,
          bleModalState: 'success',
          bleStateText: text.connectedDone,
          bleMessage: `${device.name} ${text.connected}。`,
        })
      }).catch((error: Error) => {
        this.setData({
          bleModalTitle: text.connectFail,
          bleModalState: 'failed',
          bleStateText: text.retryNeeded,
          bleMessage: error.message || text.connectFailTip,
        })
      })
    },

    disconnectBle() {
      this.setData({
        bleModalTitle: text.disconnectTitle,
        bleModalState: 'connecting',
        bleStateText: text.disconnecting,
        bleMessage: text.disconnectingTip,
      })

      bleManager.disconnectDevice().then(() => {
        this.setData({
          bleModalTitle: text.disconnectedDone,
          bleModalState: 'success',
          bleStateText: text.disconnectedDone,
          bleMessage: text.disconnectedTip,
        })
      }).catch((error: Error) => {
        this.setData({
          bleModalTitle: text.disconnectFail,
          bleModalState: 'failed',
          bleStateText: text.retryNeeded,
          bleMessage: error.message || text.disconnectFailTip,
        })
      })
    },
  },
})
