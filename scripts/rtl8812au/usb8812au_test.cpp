// SPDX-License-Identifier: GPL-2.0-only
// Descriptor, parser and firmware-state checks only. Never initializes libusb.
#include "usb8812au.h"
#include <array>
#include <cstdio>

int main() {
  namespace au = rtl8812au;
  int checks = 0, failures = 0;
  const auto check = [&](bool result, const char *name) {
    ++checks;
    if (!result) { ++failures; std::printf("FAIL %s\n", name); }
  };
  uint16_t vid = 0, pid = 0;
  check(au::parse_usb_id("0bda:8812", vid, pid) && vid == 0xbda && pid == 0x8812, "valid ID");
  check(au::is_id("0BDA:8812"), "case-insensitive ID");
  for (const auto id : {"0bda:88120", "0bda:881", "0bda:8812x", "0bda:8812:1", "bda:8812", "0x0bda:8812", "zzzz:8812", "0bda-8812", "", "0bda:+812"})
    check(!au::parse_usb_id(id, vid, pid), "invalid ID rejected");
  check(!au::is_id("2357:0150"), "Kestrel is not an AU");
  libusb_device_descriptor d{};
  d.idVendor = 0x0bda; d.idProduct = 0x8812;
  check(au::matches(d), "measured revision");
  d.bcdDevice = 1;
  check(!au::matches(d), "different revision");
  d.bcdDevice = 0; d.idProduct = 0x8813;
  check(!au::matches(d), "different product");
  std::array<libusb_endpoint_descriptor, 5> endpoints{};
  for (int n = 0; n < 5; ++n) {
    auto &e = endpoints[static_cast<size_t>(n)];
    e.bEndpointAddress = static_cast<uint8_t>(n == 0 ? 0x81 : n == 4 ? 0x85 : n + 1);
    e.bmAttributes = static_cast<uint8_t>(n == 4 ? LIBUSB_TRANSFER_TYPE_INTERRUPT : LIBUSB_TRANSFER_TYPE_BULK);
    e.wMaxPacketSize = static_cast<uint16_t>(n == 4 ? 64 : 512);
    e.bInterval = static_cast<uint8_t>(n == 4 ? 1 : 0);
  }
  libusb_interface_descriptor alt{};
  alt.bInterfaceClass = alt.bInterfaceSubClass = alt.bInterfaceProtocol = 255;
  alt.bNumEndpoints = 5; alt.endpoint = endpoints.data();
  libusb_interface iface{};
  iface.altsetting = &alt; iface.num_altsetting = 1;
  libusb_config_descriptor config{};
  config.bConfigurationValue = 1; config.bNumInterfaces = 1; config.interface = &iface;
  check(au::layout(config), "measured interface and endpoints");
  alt.bInterfaceNumber = 2;
  check(!au::layout(config), "MI_02 refused");
  alt.bInterfaceNumber = 0;
  auto saved = endpoints[1]; endpoints[1] = endpoints[0];
  check(!au::layout(config), "duplicate endpoint refused");
  endpoints[1] = saved; endpoints[1].wMaxPacketSize = 64;
  check(!au::layout(config), "different USB speed refused");
  endpoints[1] = saved; config.bNumInterfaces = 2;
  check(!au::layout(config), "composite device refused");
  devourer::FwBootStatus fw{};
  check(!au::boot_ok(fw), "default firmware state is not ready");
  fw.supported = fw.attempted = fw.checksum_ok = fw.ready_ok = true;
  check(au::boot_ok(fw), "verified firmware state");
  fw.ready_ok = false;
  check(!au::boot_ok(fw), "MCU not ready");
  fw.ready_ok = true; fw.checksum_ok = false;
  check(!au::boot_ok(fw), "firmware checksum failed");
  std::printf("RTL8812AU offline checks: %d passed, %d failed\n", checks - failures, failures);
  return failures ? 1 : 0;
}
