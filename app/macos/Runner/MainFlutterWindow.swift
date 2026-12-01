import Cocoa
import AVFoundation
import CryptoKit
import FlutterMacOS

class MainFlutterWindow: NSWindow {
  private var aboutAudioPlayer: AVAudioPlayer?
  private var aboutAudioChannel: FlutterMethodChannel?
  private var mediaPlayer: AVPlayer?
  private var mediaRequest = 0
  private let mediaQueue = DispatchQueue(label: "com.xiaye.ipod-playlist-sync.media", qos: .userInitiated)

  override func awakeFromNib() {
    let flutterViewController = FlutterViewController()
    self.contentViewController = flutterViewController
    self.setContentSize(NSSize(width: 1130, height: 715))
    self.minSize = NSSize(width: 900, height: 560)
    self.center()

    RegisterGeneratedPlugins(registry: flutterViewController)

    let channel = FlutterMethodChannel(
      name: "com.ipodplaylistsync/about_audio",
      binaryMessenger: flutterViewController.engine.binaryMessenger
    )
    channel.setMethodCallHandler { [weak self] call, result in
      switch call.method {
      case "play":
        self?.playAboutAudio(result: result)
      case "stop":
        self?.stopAboutAudio()
        result(nil)
      default:
        result(FlutterMethodNotImplemented)
      }
    }
    aboutAudioChannel = channel

    let mediaChannel = FlutterMethodChannel(
      name: "com.ipodplaylistsync/media",
      binaryMessenger: flutterViewController.engine.binaryMessenger
    )
    mediaChannel.setMethodCallHandler { [weak self] call, result in
      switch call.method {
      case "play":
        guard let path = (call.arguments as? [String: Any])?["path"] as? String else {
          result(FlutterError(code: "invalid_path", message: "媒体路径无效", details: nil)); return
        }
        let requestID = (call.arguments as? [String: Any])?["request"] as? Int ?? 0
        self?.playMedia(path: path, requestID: requestID, result: result)
      case "pause": self?.pauseMedia(); result(nil)
      case "resume": self?.mediaPlayer?.play(); result(nil)
      case "stop": self?.stopMedia(); result(nil)
      case "open":
        guard let path = (call.arguments as? [String: Any])?["path"] as? String else {
          result(FlutterError(code: "invalid_path", message: "媒体路径无效", details: nil)); return
        }
        let requestID = (call.arguments as? [String: Any])?["request"] as? Int ?? 0
        self?.openMedia(path: path, requestID: requestID, result: result)
      default: result(FlutterMethodNotImplemented)
      }
    }

    super.awakeFromNib()
  }

  private func playAboutAudio(result: @escaping FlutterResult) {
    let assetURL = Bundle.main.bundleURL
      .appendingPathComponent("Contents/Frameworks/App.framework/Resources/flutter_assets")
      .appendingPathComponent("assets/audio/about_easter_egg.wav")

    guard FileManager.default.fileExists(atPath: assetURL.path) else {
      result(FlutterError(
        code: "audio_asset_missing",
        message: "找不到应用内置音频",
        details: assetURL.path
      ))
      return
    }

    do {
      stopAboutAudio()
      let player = try AVAudioPlayer(contentsOf: assetURL)
      player.numberOfLoops = -1
      player.prepareToPlay()
      guard player.play() else {
        result(FlutterError(
          code: "audio_play_failed",
          message: "音频播放失败",
          details: nil
        ))
        return
      }
      aboutAudioPlayer = player
      result(nil)
    } catch {
      result(FlutterError(
        code: "audio_play_failed",
        message: "音频播放失败：\(error.localizedDescription)",
        details: nil
      ))
    }
  }

  private func stopAboutAudio() {
    aboutAudioPlayer?.stop()
    aboutAudioPlayer = nil
  }

  private func playMedia(path: String, requestID: Int, result: @escaping FlutterResult) {
    let source = URL(fileURLWithPath: path)
    guard FileManager.default.fileExists(atPath: source.path) else {
      result(FlutterError(code: "media_missing", message: "媒体文件不存在", details: path)); return
    }
    mediaRequest += 1
    let nativeRequest = mediaRequest
    mediaQueue.async { [weak self] in
      do {
        let cached = try self?.cachedMediaURL(for: source) ?? source
        DispatchQueue.main.async {
          guard let self, nativeRequest == self.mediaRequest else {
            result(nil)
            return
          }
          self.stopMediaPlayerOnly()
          self.mediaPlayer = AVPlayer(url: cached)
          self.mediaPlayer?.play()
          result(nil)
        }
      } catch {
        DispatchQueue.main.async {
          guard let self, nativeRequest == self.mediaRequest else { result(nil); return }
          result(FlutterError(code: "media_cache_failed", message: "准备媒体缓存失败：\(error.localizedDescription)", details: path))
        }
      }
    }
  }

  private func openMedia(path: String, requestID: Int, result: @escaping FlutterResult) {
    let source = URL(fileURLWithPath: path)
    guard FileManager.default.fileExists(atPath: source.path) else {
      result(FlutterError(code: "media_missing", message: "媒体文件不存在", details: path)); return
    }
    mediaRequest += 1
    let nativeRequest = mediaRequest
    mediaQueue.async { [weak self] in
      do {
        let cached = try self?.cachedMediaURL(for: source) ?? source
        DispatchQueue.main.async {
          guard let self, nativeRequest == self.mediaRequest else { result(nil); return }
          self.stopMediaPlayerOnly()
          NSWorkspace.shared.open(cached)
          result(nil)
        }
      } catch {
        DispatchQueue.main.async { result(FlutterError(code: "media_cache_failed", message: "准备媒体缓存失败：\(error.localizedDescription)", details: path)) }
      }
    }
  }

  private func cachedMediaURL(for source: URL) throws -> URL {
    let attributes = try FileManager.default.attributesOfItem(atPath: source.path)
    let size = (attributes[.size] as? NSNumber)?.int64Value ?? 0
    let modified = (attributes[.modificationDate] as? Date)?.timeIntervalSince1970 ?? 0
    let identity = "\(source.standardizedFileURL.path)|\(size)|\(modified)"
    let digest = SHA256.hash(data: Data(identity.utf8)).map { String(format: "%02x", $0) }.joined()
    let directory = try FileManager.default.url(for: .cachesDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
      .appendingPathComponent("com.xiaye.ipod-playlist-sync", isDirectory: true)
      .appendingPathComponent("media", isDirectory: true)
    try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
    let destination = directory.appendingPathComponent("\(digest)-\(source.lastPathComponent)")
    if !FileManager.default.fileExists(atPath: destination.path) {
      try FileManager.default.copyItem(at: source, to: destination)
    }
    return destination
  }

  private func pauseMedia() {
    mediaRequest += 1
    mediaPlayer?.pause()
  }

  private func stopMedia() {
    mediaRequest += 1
    stopMediaPlayerOnly()
  }

  private func stopMediaPlayerOnly() {
    mediaPlayer?.pause()
    mediaPlayer?.replaceCurrentItem(with: nil)
    mediaPlayer = nil
  }

  override func performClose(_ sender: Any?) {
    NSApp.terminate(sender)
  }

  override func close() {
    NSApp.terminate(nil)
  }

  override func performKeyEquivalent(with event: NSEvent) -> Bool {
    let modifiers = event.modifierFlags.intersection(.deviceIndependentFlagsMask)
    if event.charactersIgnoringModifiers?.lowercased() == "w"
        && modifiers == .command {
      orderOut(nil)
      return true
    }
    return super.performKeyEquivalent(with: event)
  }

  @IBAction func hideWindow(_ sender: Any?) {
    orderOut(sender)
  }
}
