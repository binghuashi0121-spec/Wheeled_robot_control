App<IAppOption>({
  globalData: {},
  onLaunch() {
    wx.setStorageSync('robotLastLaunch', Date.now())
  },
})
