type RobotTelemetry = {
  batteryPercent: number
}

Component({
  data: {
    deviceName: 'RWL-01',
    targetSpeedText: '0.5 m/s',
    batteryPercentText: '76%',
  },

  lifetimes: {
    attached() {
      this.loadDetailData()
    },
  },

  pageLifetimes: {
    show() {
      this.loadDetailData()
    },
  },

  methods: {
    loadDetailData() {
      const savedConfig = wx.getStorageSync('robotConfig') as { speedLimit?: number } | ''
      const speedLimit = savedConfig && savedConfig.speedLimit ? Number(savedConfig.speedLimit) : 50
      const savedTelemetry = wx.getStorageSync('robotTelemetry') as Partial<RobotTelemetry> | ''
      const batteryPercent = savedTelemetry && savedTelemetry.batteryPercent !== undefined
        ? Number(savedTelemetry.batteryPercent)
        : 76

      this.setData({
        targetSpeedText: `${(speedLimit / 100).toFixed(1)} m/s`,
        batteryPercentText: `${Math.max(0, Math.min(100, batteryPercent)).toFixed(0)}%`,
      })
    },

    goBack() {
      wx.navigateBack()
    },
  },
})
