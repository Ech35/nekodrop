"""Add RTL8812AU to the existing USB radio after rtl/usb/c822 patches.

Uses the same executable and IPC as the other Realtek adapters. Keep AU-only
identity/firmware checks out of the Kestrel and PCIe paths. Source anchors are
checked so an upstream change fails the build instead of silently mispatching.
"""
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent


def replace(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f"RTL8812AU source anchor changed: {old[:90]!r}")
    return text.replace(old, new)


def patch(root):
    radio = root / "radio"
    for filename in ("usb8812au.h", "usb8812au_test.cpp"):
        shutil.copyfile(HERE / "rtl8812au" / filename, radio / filename)
    source = radio / "winawdl_radio.cpp"
    text = source.read_text(encoding="utf-8")
    if "nekodrop (RTL8812AU)" not in text:
        text = replace(text, '#include "kestrel/KestrelUsbIds.h"',
                       '#include "kestrel/KestrelUsbIds.h"\n'
                       '#include "usb8812au.h" /* nekodrop (RTL8812AU) */')
        text = replace(text, 'bool stopping() { return g_devourer_should_stop; }',
                       'std::atomic<bool> au_rx_ended{false};\n'
                       'bool stopping() { return g_devourer_should_stop || au_rx_ended.load(); }')
        text = replace(text, '''    else if (argument == "--usb" && i + 1 < argc)
      options.usb_id = argv[++i];''', '''    else if (argument == "--usb" && i + 1 < argc) {
      if (!options.usb_id.empty()) return std::nullopt;
      options.usb_id = argv[++i];
    }''')
        text = replace(text, '  return options;\n}', '''  if (!options.usb_id.empty()) {
    uint16_t vid = 0, pid = 0;
    if (!rtl8812au::parse_usb_id(options.usb_id, vid, pid) ||
        (!rtl8812au::is_id(vid, pid) &&
         !kestrel::variant_for_usb_id(vid, pid))) return std::nullopt;
    if (rtl8812au::is_id(vid, pid)) {
      const std::string_view arg(argv[1]);
      unsigned parsed = 0;
      const auto result = std::from_chars(arg.data(), arg.data() + arg.size(), parsed);
      if (result.ec != std::errc{} || result.ptr != arg.data() + arg.size() ||
          parsed == 0 || parsed > 165 || parsed != options.channel ||
          options.width_mhz != 20) return std::nullopt;
    }
  }
  return options;
}''')
        text = replace(text, '''  PipeServer pipe(RADIO_LINK_PIPE_NAME, stopping);
  if (!pipe.valid()) {
    logger->error("radio: cannot create {} ({}): already running?",
                  RADIO_LINK_PIPE_NAME, GetLastError());
    return 1;
  }
''', '''  const bool au_usb = rtl8812au::is_id(options->usb_id);
  std::unique_ptr<PipeServer> pipe_owner;
  const auto open_pipe = [&] {
    pipe_owner = std::make_unique<PipeServer>(RADIO_LINK_PIPE_NAME, stopping);
    if (pipe_owner->valid()) return true;
    logger->error("radio: cannot create {} ({}): already running?",
                  RADIO_LINK_PIPE_NAME, GetLastError());
    return false;
  };
  // Preserve the original early pipe on other chips. AU initialization must
  // finish before awdld starts its ten-second HELLO deadline.
  if (!au_usb && !open_pipe()) return 1;
''')
        text = replace(text, '  if (!options->usb_id.empty()) {\n    uint16_t vid',
                       '''  if (au_usb) {
    if (rtl8812au::open(usb_session) != 0) return 1;
    config.tuning.teardown_power_down = true;
    radio_owner = driver.CreateRadio(usb_session.handle(), usb_session.context(),
                                      usb_session.lock(), config);
  } else if (!options->usb_id.empty()) {
    uint16_t vid''')
        text = replace(text, '    radio->InitWrite(\n',
                       '    const auto init = au_usb ? rtl8812au::initialize :\n'
                       '        +[](IRadio &device, SelectedChannel selected) { device.InitWrite(selected); };\n'
                       '    init(*radio,\n')
        text = replace(text, '  /* nekodrop (RTL8852B TX power):', '''  if (au_usb && !rtl8812au::ready(*radio, channel)) {
    logger->error("radio: RTL8812AU firmware or selected channel is not ready");
    radio->Stop();
    return 1;
  }
  if (au_usb && !open_pipe()) {
    radio->Stop();
    return 1;
  }
  PipeServer &pipe = *pipe_owner;
  /* nekodrop (RTL8852B TX power):''')
        text = replace(text, '''    radio->StartRxLoop([&](const Packet &packet) {
      forward_received(packet, pipe, session, capture.get(), message);
    });''', '''    const auto receive = [&] {
      radio->StartRxLoop([&](const Packet &packet) {
        forward_received(packet, pipe, session, capture.get(), message);
      });
    };
    if (!au_usb) { receive(); return; }
    try { receive(); }
    catch (const std::exception &error) {
      logger->error("radio: RTL8812AU receive loop ended: {}", error.what());
    }
    // Wake the pipe's existing stop poll after USB removal. The Supervisor
    // already handles a radio process exiting; no new reconnect mode is added.
    if (!g_devourer_should_stop) au_rx_ended.store(true);''')
        text = replace(text, '  radio->Stop();\n  return 0;',
                       '  radio->Stop();\n  return au_rx_ended.load() ? 1 : 0;')
        text = replace(text, '  while (!stopping() && !served && pipe.wait_for_client()) {',
                       '  const auto serve = [&] {\n'
                       '  while (!stopping() && !served && pipe.wait_for_client()) {')
        text = replace(text, '    pipe.drop_client();\n  }\n  logger->set_level',
                       '    pipe.drop_client();\n  }\n  };\n'
                       '  if (!au_usb) serve();\n'
                       '  else {\n'
                       '    try { serve(); }\n'
                       '    catch (const std::exception &error) {\n'
                       '      logger->error("radio: RTL8812AU client loop ended: {}", error.what());\n'
                       '      au_rx_ended.store(true);\n'
                       '    }\n'
                       '  }\n  logger->set_level')
        source.write_text(text, encoding="utf-8", newline="\n")

    cmake = radio / "CMakeLists.txt"
    text = cmake.read_text(encoding="utf-8")
    if "nekodrop (RTL8812AU)" not in text:
        text = replace(text, 'set(DEVOURER_KESTREL_8852B ON',
                       '# nekodrop (RTL8812AU): Jaguar1 uses the existing USB transport.\n'
                       'set(DEVOURER_JAGUAR1 ON CACHE BOOL "" FORCE)\n'
                       'set(DEVOURER_KESTREL_8852B ON')
        text += '''
winawdl_radio_program(rtl8812au_usb_test usb8812au_test.cpp)
target_include_directories(rtl8812au_usb_test PRIVATE "${WINAWDL_ROOT}/upstream/devourer/examples/common")
target_compile_definitions(rtl8812au_usb_test PRIVATE NOMINMAX)
'''
        cmake.write_text(text, encoding="utf-8", newline="\n")

    driver = root / "upstream/devourer/src/WiFiDriver.cpp"
    text = driver.read_text(encoding="utf-8")
    if "nekodrop (RTL8812AU)" not in text:
        text = replace(text, '  uint8_t chip_id = *chip_id_read;', '''  uint8_t chip_id = *chip_id_read;
  // nekodrop (RTL8812AU): EU can share this PID. Recheck after open(),
  // before any HAL constructor; all other devices retain original dispatch.
  if (vid == 0x0bda && pid == 0x8812 && chip_id != 0x04) {
    _logger->error("RTL8812AU identity changed before radio creation");
    return nullptr;
  }''')
        driver.write_text(text, encoding="utf-8", newline="\n")
    print("RTL8812AU: existing USB radio, Jaguar1, checked bring-up and offline tests")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: patch-radio-8812au.py WINAWDL_ROOT")
    patch(Path(sys.argv[1]))
