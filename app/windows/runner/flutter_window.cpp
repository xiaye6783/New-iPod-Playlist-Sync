#include "flutter_window.h"

#include <filesystem>
#include <optional>
#include <string>

#include <flutter/standard_method_codec.h>
#include <mmsystem.h>
#include <shellapi.h>

#include "flutter/generated_plugin_registrant.h"
#include "utils.h"

namespace {

std::filesystem::path AboutAudioPath() {
  wchar_t executable[MAX_PATH];
  const DWORD length = ::GetModuleFileNameW(nullptr, executable, MAX_PATH);
  if (length == 0 || length >= MAX_PATH) {
    return std::filesystem::path();
  }
  return std::filesystem::path(executable).parent_path() / L"data" /
         L"flutter_assets" / L"assets" / L"audio" / L"about_easter_egg.wav";
}

void StopAboutAudio() { ::PlaySoundW(nullptr, nullptr, 0); }

constexpr wchar_t kMediaAlias[] = L"ipod_playlist_sync_media";

void StopMedia() {
  ::mciSendStringW((std::wstring(L"stop ") + kMediaAlias).c_str(), nullptr, 0,
                   nullptr);
  ::mciSendStringW((std::wstring(L"close ") + kMediaAlias).c_str(), nullptr, 0,
                   nullptr);
}

std::optional<std::filesystem::path>
MediaPath(const flutter::MethodCall<flutter::EncodableValue> &call) {
  if (call.arguments() == nullptr) {
    return std::nullopt;
  }
  const auto *arguments = std::get_if<flutter::EncodableMap>(call.arguments());
  if (arguments == nullptr) {
    return std::nullopt;
  }
  const auto found = arguments->find(flutter::EncodableValue("path"));
  if (found == arguments->end()) {
    return std::nullopt;
  }
  const auto *utf8_path = std::get_if<std::string>(&found->second);
  if (utf8_path == nullptr || utf8_path->empty()) {
    return std::nullopt;
  }
  return std::filesystem::u8path(*utf8_path);
}

bool SendMediaCommand(const std::wstring &command) {
  return ::mciSendStringW(command.c_str(), nullptr, 0, nullptr) == 0;
}

std::wstring Utf16FromUtf8(const std::string &utf8) {
  if (utf8.empty()) return std::wstring();
  const int length = ::MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS,
                                           utf8.data(), static_cast<int>(utf8.size()),
                                           nullptr, 0);
  if (length <= 0) return std::wstring();
  std::wstring result(static_cast<size_t>(length), L'\0');
  if (::MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, utf8.data(),
                            static_cast<int>(utf8.size()), result.data(),
                            length) <= 0) {
    return std::wstring();
  }
  return result;
}

} // namespace

FlutterWindow::FlutterWindow(const flutter::DartProject &project)
    : project_(project) {}

FlutterWindow::~FlutterWindow() {}

bool FlutterWindow::OnCreate() {
  if (!Win32Window::OnCreate()) {
    return false;
  }

  RECT frame = GetClientArea();

  // The size here must match the window dimensions to avoid unnecessary surface
  // creation / destruction in the startup path.
  flutter_controller_ = std::make_unique<flutter::FlutterViewController>(
      frame.right - frame.left, frame.bottom - frame.top, project_);
  // Ensure that basic setup of the controller was successful.
  if (!flutter_controller_->engine() || !flutter_controller_->view()) {
    return false;
  }
  RegisterPlugins(flutter_controller_->engine());

  about_audio_channel_ =
      std::make_unique<flutter::MethodChannel<flutter::EncodableValue>>(
          flutter_controller_->engine()->messenger(),
          "com.ipodplaylistsync/about_audio",
          &flutter::StandardMethodCodec::GetInstance());
  about_audio_channel_->SetMethodCallHandler(
      [](const flutter::MethodCall<flutter::EncodableValue> &call,
         std::unique_ptr<flutter::MethodResult<flutter::EncodableValue>>
             result) {
        if (call.method_name() == "stop") {
          StopAboutAudio();
          result->Success();
          return;
        }
        if (call.method_name() != "play") {
          result->NotImplemented();
          return;
        }

        const std::filesystem::path audio_path = AboutAudioPath();
        if (audio_path.empty() ||
            !std::filesystem::is_regular_file(audio_path)) {
          result->Error(
              "audio_asset_missing",
              Utf8FromUtf16(
                  L"\u627E\u4E0D\u5230\u5E94\u7528\u5185\u7F6E\u97F3\u9891"));
          return;
        }
        StopAboutAudio();
        const BOOL started =
            ::PlaySoundW(audio_path.c_str(), nullptr,
                         SND_FILENAME | SND_ASYNC | SND_LOOP | SND_NODEFAULT);
        if (!started) {
          result->Error("audio_play_failed",
                        Utf8FromUtf16(L"\u97F3\u9891\u64AD\u653E\u5931\u8D25"));
          return;
        }
        result->Success();
      });

  media_channel_ =
      std::make_unique<flutter::MethodChannel<flutter::EncodableValue>>(
          flutter_controller_->engine()->messenger(),
          "com.ipodplaylistsync/media",
          &flutter::StandardMethodCodec::GetInstance());
  media_channel_->SetMethodCallHandler(
      [](const flutter::MethodCall<flutter::EncodableValue> &call,
         std::unique_ptr<flutter::MethodResult<flutter::EncodableValue>>
             result) {
        if (call.method_name() == "stop") {
          StopMedia();
          result->Success();
          return;
        }
        if (call.method_name() == "pause") {
          if (SendMediaCommand(std::wstring(L"pause ") + kMediaAlias)) {
            result->Success();
          } else {
            result->Error(
                "media_pause_failed",
                Utf8FromUtf16(L"\u6682\u505C\u5A92\u4F53\u5931\u8D25"));
          }
          return;
        }
        if (call.method_name() == "resume") {
          if (SendMediaCommand(std::wstring(L"resume ") + kMediaAlias)) {
            result->Success();
          } else {
            result->Error(
                "media_resume_failed",
                Utf8FromUtf16(L"\u7EE7\u7EED\u64AD\u653E\u5931\u8D25"));
          }
          return;
        }
        if (call.method_name() != "play" && call.method_name() != "open") {
          result->NotImplemented();
          return;
        }

        const std::optional<std::filesystem::path> media_path = MediaPath(call);
        std::error_code path_error;
        if (!media_path ||
            !std::filesystem::is_regular_file(*media_path, path_error)) {
          result->Error(
              "media_missing",
              Utf8FromUtf16(L"\u5A92\u4F53\u6587\u4EF6\u4E0D\u5B58\u5728"));
          return;
        }

        if (call.method_name() == "open") {
          const HINSTANCE opened =
              ::ShellExecuteW(nullptr, L"open", media_path->c_str(), nullptr,
                              media_path->parent_path().c_str(), SW_SHOWNORMAL);
          if (reinterpret_cast<INT_PTR>(opened) <= 32) {
            result->Error(
                "media_open_failed",
                Utf8FromUtf16(L"\u65E0\u6CD5\u7528\u7CFB\u7EDF\u64AD\u653E"
                              L"\u5668\u6253\u5F00\u6587\u4EF6"));
            return;
          }
          result->Success();
          return;
        }

        StopMedia();
        const std::wstring open_command = std::wstring(L"open \"") +
                                          media_path->wstring() + L"\" alias " +
                                          kMediaAlias;
        if (!SendMediaCommand(open_command) ||
            !SendMediaCommand(std::wstring(L"play ") + kMediaAlias)) {
          StopMedia();
          result->Error("media_play_failed",
                        Utf8FromUtf16(L"\u5A92\u4F53\u64AD\u653E\u5931\u8D25"));
          return;
        }
        result->Success();
      });

  window_channel_ =
      std::make_unique<flutter::MethodChannel<flutter::EncodableValue>>(
          flutter_controller_->engine()->messenger(),
          "com.ipodplaylistsync/window",
          &flutter::StandardMethodCodec::GetInstance());
  window_channel_->SetMethodCallHandler(
      [this](const flutter::MethodCall<flutter::EncodableValue> &call,
             std::unique_ptr<flutter::MethodResult<flutter::EncodableValue>> result) {
        if (call.method_name() != "setTitle" || call.arguments() == nullptr) {
          result->NotImplemented();
          return;
        }
        const auto *arguments = std::get_if<flutter::EncodableMap>(call.arguments());
        if (arguments == nullptr) {
          result->Error("invalid_title", "The title argument is invalid.");
          return;
        }
        const auto found = arguments->find(flutter::EncodableValue("title"));
        if (found == arguments->end()) {
          result->Error("invalid_title", "The title argument is missing.");
          return;
        }
        const auto *title = std::get_if<std::string>(&found->second);
        const std::wstring wide_title = title == nullptr ? L"" : Utf16FromUtf8(*title);
        if (wide_title.empty() || GetHandle() == nullptr) {
          result->Error("invalid_title", "The title is empty.");
          return;
        }
        ::SetWindowTextW(GetHandle(), wide_title.c_str());
        result->Success();
      });
  SetChildContent(flutter_controller_->view()->GetNativeWindow());

  flutter_controller_->engine()->SetNextFrameCallback([&]() { this->Show(); });

  // Flutter can complete the first frame before the "show window" callback is
  // registered. The following call ensures a frame is pending to ensure the
  // window is shown. It is a no-op if the first frame hasn't completed yet.
  flutter_controller_->ForceRedraw();

  return true;
}

void FlutterWindow::OnDestroy() {
  StopAboutAudio();
  StopMedia();
  if (about_audio_channel_) {
    about_audio_channel_->SetMethodCallHandler(nullptr);
    about_audio_channel_.reset();
  }
  if (media_channel_) {
    media_channel_->SetMethodCallHandler(nullptr);
    media_channel_.reset();
  }
  if (window_channel_) {
    window_channel_->SetMethodCallHandler(nullptr);
    window_channel_.reset();
  }
  if (flutter_controller_) {
    flutter_controller_ = nullptr;
  }

  Win32Window::OnDestroy();
}

LRESULT
FlutterWindow::MessageHandler(HWND hwnd, UINT const message,
                              WPARAM const wparam,
                              LPARAM const lparam) noexcept {
  // Give Flutter, including plugins, an opportunity to handle window messages.
  if (flutter_controller_) {
    std::optional<LRESULT> result =
        flutter_controller_->HandleTopLevelWindowProc(hwnd, message, wparam,
                                                      lparam);
    if (result) {
      return *result;
    }
  }

  switch (message) {
  case WM_FONTCHANGE:
    flutter_controller_->engine()->ReloadSystemFonts();
    break;
  }

  return Win32Window::MessageHandler(hwnd, message, wparam, lparam);
}
