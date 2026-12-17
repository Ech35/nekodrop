# Local MSVC build only. Compile the same files as libusb's libusb_static.vcxproj.
function(pkg_check_modules name)
  if(NOT name STREQUAL "libusb" OR NOT "${ARGN}" STREQUAL "REQUIRED;IMPORTED_TARGET;libusb-1.0")
    message(FATAL_ERROR "Only the pinned libusb source build is supported here")
  endif()
  set(src "${LIBUSB_SOURCE}/libusb")
  add_library(au_libusb STATIC
    "${src}/core.c" "${src}/descriptor.c" "${src}/hotplug.c"
    "${src}/io.c" "${src}/strerror.c" "${src}/sync.c"
    "${src}/os/events_windows.c" "${src}/os/threads_windows.c"
    "${src}/os/windows_common.c" "${src}/os/windows_usbdk.c"
    "${src}/os/windows_winusb.c")
  target_include_directories(au_libusb PRIVATE "${LIBUSB_SOURCE}/msvc")
  target_include_directories(au_libusb SYSTEM PUBLIC "${src}")
  add_library(PkgConfig::libusb ALIAS au_libusb)
endfunction()
