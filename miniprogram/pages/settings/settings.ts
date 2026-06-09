import { bleManager, BleDevice } from '../../utils/ble'

Component({
  data: {
    deviceName: 'RWL-01',
    robotName: 'NaiLong-V1.0',
    connectionState: '未连接',
    isConnected: false,
    bluetoothDevices: [] as BleDevice[],
    speedLimit: 70,
    speedLimitText: '0.7',
    gaitHeight: '中等',
    sensitivity: 70,
    bleModalVisible: false,
    bleModalTitle: '蓝牙连接',
    bleModalState: 'idle',
    bleStateText: '等待搜索',
    bleMessage: '点击开始搜索附近的 RWL 设备。',
  },

  lifetimes: {
    attached() {
      const savedConfig = wx.getStorageSync('robotConfig') as {
        speedLimit?: number
        gaitHeight?: string
        sensitivity?: number
      } | ''

      if (savedConfig) {
        const speedLimit = savedConfig.speedLimit || 70
        this.setData({
          speedLimit,
          speedLimitText: this.formatSpeedLimit(speedLimit),
          gaitHeight: savedConfig.gaitHeight || '中等',
          sensitivity: savedConfig.sensitivity || 70,
        })
      }

      bleManager.onStateChange(state => {
        this.setData({
          isConnected: state.connected,
          connectionState: state.connected ? '已连接' : '未连接',
        })
      })
    },
  },

  methods: {
    noop() {},

    goHome() {
      wx.redirectTo({ url: '/pages/index/index' })
    },

    goControl() {
      wx.redirectTo({ url: '/pages/control/control' })
    },

    goSettings() {},

    openBleDialog() {
      this.setData({
        bleModalVisible: true,
        bleModalTitle: '蓝牙连接',
        bleModalState: 'idle',
        bleStateText: '等待搜索',
        bleMessage: '点击开始搜索附近的 RWL 设备。',
      })
    },

    closeBleDialog() {
      this.setData({ bleModalVisible: false })
    },

    startBleScan() {
      this.setData({
        bleModalTitle: '搜索设备',
        bleModalState: 'scanning',
        bleStateText: '正在搜索',
        bleMessage: '正在搜索附近蓝牙设备，请保持机器人通电。',
        bluetoothDevices: [],
      })

      bleManager.startScan(devices => {
        this.setData({
          bluetoothDevices: devices,
          bleModalTitle: '选择设备',
          bleModalState: 'devices',
          bleStateText: devices.length ? '发现设备' : '继续监听',
          bleMessage: devices.length ? '请选择要连接的机器人。' : '未发现 RWL 设备，可继续等待或重新搜索。',
        })
      }).catch((error: Error) => {
        this.setData({
          bleModalTitle: '蓝牙不可用',
          bleModalState: 'adapterOff',
          bleStateText: '蓝牙不可用',
          bleMessage: error.message || '请确认手机蓝牙已打开，并允许小程序使用蓝牙。',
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
        bleModalTitle: '连接中',
        bleModalState: 'connecting',
        bleStateText: '连接中',
        bleMessage: `正在连接 ${device.name}...`,
      })

      bleManager.connectDevice(device).then(() => {
        this.setData({
          bleModalTitle: '连接成功',
          bleModalState: 'success',
          bleStateText: '连接完成',
          bleMessage: `${device.name} 已连接。`,
        })
      }).catch((error: Error) => {
        this.setData({
          bleModalTitle: '连接失败',
          bleModalState: 'failed',
          bleStateText: '需要重试',
          bleMessage: error.message || '连接失败，请靠近机器人后重试。',
        })
      })
    },

    disconnectBle() {
      this.setData({
        bleModalTitle: '断开连接',
        bleModalState: 'connecting',
        bleStateText: '正在断开',
        bleMessage: '正在断开当前蓝牙连接...',
      })

      bleManager.disconnectDevice().then(() => {
        this.setData({
          bleModalTitle: '已断开连接',
          bleModalState: 'success',
          bleStateText: '断开完成',
          bleMessage: '机器人蓝牙连接已断开。',
        })
      }).catch((error: Error) => {
        this.setData({
          bleModalTitle: '断开失败',
          bleModalState: 'failed',
          bleStateText: '需要重试',
          bleMessage: error.message || '断开失败，请稍后重试。',
        })
      })
    },

    formatSpeedLimit(value: number) {
      return (Number(value) / 100).toFixed(1)
    },

    changeSpeed(event: WechatMiniprogram.SliderChange) {
      const speedLimit = Number(event.detail.value)
      this.setData({
        speedLimit,
        speedLimitText: this.formatSpeedLimit(speedLimit),
      })
    },

    changeSensitivity(event: WechatMiniprogram.SliderChange) {
      this.setData({ sensitivity: Number(event.detail.value) })
    },

    changeGait(event: WechatMiniprogram.TouchEvent) {
      const gaitHeight = String(event.currentTarget.dataset.level || '中等')
      this.setData({ gaitHeight })
    },

    resetConfig() {
      this.setData({
        robotName: 'NaiLong-V1.0',
        speedLimit: 70,
        speedLimitText: '0.7',
        gaitHeight: '中等',
        sensitivity: 70,
      })
      wx.showToast({ title: '已恢复默认配置', icon: 'none' })
    },

    editRobotName() {
      wx.showToast({ title: '名称编辑入口已预留', icon: 'none' })
    },

    saveConfig() {
      wx.setStorageSync('robotConfig', {
        speedLimit: this.data.speedLimit,
        gaitHeight: this.data.gaitHeight,
        sensitivity: this.data.sensitivity,
      })
      wx.showToast({ title: '配置已保存', icon: 'success' })
    },
  },
})
