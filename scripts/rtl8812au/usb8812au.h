// SPDX-License-Identifier: GPL-2.0-only
// RTL8812AU support for the existing winawdl USB transport. These checks are
// deliberately separate from Kestrel and never open a PCI register proxy.
#pragma once
#include "DeviceSession.h"
#include "IRadio.h"
#include <charconv>
#include <cstdio>
#include <memory>
#include <string_view>
#ifdef _WIN32
#include <timeapi.h>
#pragma comment(lib, "winmm.lib")
#endif

namespace rtl8812au {
inline bool parse_usb_id(std::string_view spec, uint16_t &vid, uint16_t &pid) {
  if (spec.size() != 9 || spec[4] != ':') return false;
  const auto v = std::from_chars(spec.data(), spec.data() + 4, vid, 16);
  const auto p = std::from_chars(spec.data() + 5, spec.data() + 9, pid, 16);
  return v.ec == std::errc{} && p.ec == std::errc{} &&
         v.ptr == spec.data() + 4 && p.ptr == spec.data() + 9;
}
inline bool is_id(uint16_t vid, uint16_t pid) {
  return vid == 0x0bda && pid == 0x8812;
}
inline bool is_id(std::string_view spec) {
  uint16_t vid = 0, pid = 0;
  return parse_usb_id(spec, vid, pid) && is_id(vid, pid);
}
inline bool matches(const libusb_device_descriptor &d) {
  return is_id(d.idVendor, d.idProduct) && d.bcdDevice == 0;
}

// Measured high-speed, non-composite configuration. Extend only after a
// different layout has actually been validated; never assume an MI_02 child.
inline bool layout(const libusb_config_descriptor &c) {
  if (c.bConfigurationValue != 1 || c.bNumInterfaces != 1 || !c.interface ||
      c.interface->num_altsetting != 1 || !c.interface->altsetting) return false;
  const auto &i = *c.interface->altsetting;
  if (i.bInterfaceNumber || i.bAlternateSetting || i.bInterfaceClass != 255 ||
      i.bInterfaceSubClass != 255 || i.bInterfaceProtocol != 255 ||
      i.bNumEndpoints != 5 || !i.endpoint) return false;
  unsigned seen = 0;
  for (int n = 0; n < i.bNumEndpoints; ++n) {
    const auto &e = i.endpoint[n];
    unsigned bit = 0;
    if (e.bEndpointAddress == 0x85) {
      if (e.bmAttributes != LIBUSB_TRANSFER_TYPE_INTERRUPT ||
          e.wMaxPacketSize != 64 || e.bInterval != 1) return false;
      bit = 1u << 5;
    } else {
      if (e.bEndpointAddress != 0x81 &&
          (e.bEndpointAddress < 2 || e.bEndpointAddress > 4)) return false;
      if (e.bmAttributes != LIBUSB_TRANSFER_TYPE_BULK ||
          e.wMaxPacketSize != 512) return false;
      bit = 1u << (e.bEndpointAddress & 15);
    }
    if (seen & bit) return false;
    seen |= bit;
  }
  return seen == 0x3e;
}

inline int fail(const char *message, int detail = 0) {
  std::fprintf(stderr, "radio: RTL8812AU %s (detail=%d)\n", message, detail);
  return 1;
}

// No reset or configuration switch is needed on the measured unit. Acquire
// the per-device lock before claiming interface 0 and transfer all resources
// to DeviceSession so every early return releases them in the correct order.
inline int open(devourer::DeviceSession &session) {
  libusb_context *ctx = nullptr;
  int rc = libusb_init(&ctx);
  if (rc != 0) return fail("libusb initialization failed", rc);
  session.adopt_context(ctx);
  libusb_device **raw = nullptr;
  const auto count = libusb_get_device_list(ctx, &raw);
  if (count < 0) return fail("enumeration failed", static_cast<int>(count));
  auto free_list = [](libusb_device **p) { libusb_free_device_list(p, 1); };
  std::unique_ptr<libusb_device *, decltype(free_list)> list(raw, free_list);
  libusb_device *target = nullptr;
  unsigned found = 0;
  for (ssize_t n = 0; n < count; ++n) {
    libusb_device_descriptor d{};
    rc = libusb_get_device_descriptor(raw[n], &d);
    if (rc != 0) return fail("descriptor read failed", rc);
    if (!matches(d)) continue;
    if (d.bNumConfigurations != 1) return fail("unexpected configuration count");
    target = raw[n];
    ++found;
  }
  if (found != 1) return fail("requires one 0bda:8812 REV_0000 device", static_cast<int>(found));
  libusb_config_descriptor *config = nullptr;
  rc = libusb_get_active_config_descriptor(target, &config);
  if (rc != 0) return fail("active configuration read failed", rc);
  std::unique_ptr<libusb_config_descriptor, decltype(&libusb_free_config_descriptor)>
      desc(config, libusb_free_config_descriptor);
  if (!layout(*config)) return fail("interface or endpoints outside validated scope");

  auto lock = std::make_shared<devourer::UsbDeviceLock>();
  if (lock->try_acquire(target, nullptr) != devourer::UsbDeviceLock::Result::Acquired)
    return fail("exclusive device lock unavailable");
  session.adopt_lock(lock);
  libusb_device_handle *handle = nullptr;
  rc = libusb_open(target, &handle);
  if (rc != 0) return fail("open failed; check WinUSB binding", rc);
  std::unique_ptr<libusb_device_handle, decltype(&libusb_close)> guard(handle, libusb_close);
  int active = 0;
  rc = libusb_get_configuration(handle, &active);
  if (rc != 0 || active != 1) return fail("configuration is not active", rc);
  rc = libusb_claim_interface(handle, 0);
  if (rc != 0) return fail("claim interface 0 failed", rc);
  session.adopt_handle(guard.release(), 0);
  // RTL8812EU shares this PID. SYS_CFG2=04 distinguishes the measured AU.
  unsigned char chip = 0;
  rc = libusb_control_transfer(handle, 0xc0, 5, 0x00fc, 0, &chip, 1, 1000);
  if (rc != 1 || chip != 0x04) return fail("SYS_CFG2 is not RTL8812AU", rc == 1 ? chip : rc);
  return 0;
}

inline bool boot_ok(const devourer::FwBootStatus &fw) {
  return fw.supported && fw.attempted && fw.checksum_ok && fw.ready_ok;
}
inline bool ready(IRadio &radio, uint8_t channel) {
  const auto caps = radio.GetAdapterCaps();
  const auto selected = radio.GetSelectedChannel();
  return boot_ok(radio.GetFwBootStatus()) && caps.supported && caps.chip_id == 4 &&
         caps.variant && std::string_view(caps.variant) == "8812A" &&
         caps.generation == devourer::ChipGeneration::Jaguar1 && caps.transport &&
         std::string_view(caps.transport) == "usb" &&
         selected.Channel == channel && selected.ChannelWidth == CHANNEL_WIDTH_20;
}

// Pair the finer Windows timer only around HAL initialization. Coarse timer
// waits otherwise push USB2 bring-up beyond awdld's HELLO deadline.
inline void initialize(IRadio &radio, SelectedChannel selected) {
#ifdef _WIN32
  struct Timer {
    bool active = timeBeginPeriod(1) == TIMERR_NOERROR;
    ~Timer() { if (active) timeEndPeriod(1); }
  } timer;
#endif
  radio.InitWrite(selected);
}
} // namespace rtl8812au
