import AVFoundation
import Foundation
import Observation

/// Records voice dictation on iPhone as AAC `.m4a` bytes for gRPC TranscribeAudio.
@MainActor
@Observable
final class AudioRecorderManager {
    var isRecording = false
    var errorMessage: String?

    private var recorder: AVAudioRecorder?
    private var recordingURL: URL?

    func toggleRecording() async -> Data? {
        if isRecording {
            return stopRecording()
        } else {
            await startRecording()
            return nil
        }
    }

    func startRecording() async {
        errorMessage = nil
        #if os(iOS)
        let granted = await AVAudioApplication.requestRecordPermission()
        guard granted else {
            errorMessage = "Permisiunea pentru microfon a fost refuzată."
            return
        }
        do {
            let session = AVAudioSession.sharedInstance()
            try session.setCategory(.playAndRecord, mode: .spokenAudio, options: [.defaultToSpeaker])
            try session.setActive(true)
            let url = FileManager.default.temporaryDirectory.appendingPathComponent("mc_voice.m4a")
            let settings: [String: Any] = [
                AVFormatIDKey: Int(kAudioFormatMPEG4AAC),
                AVSampleRateKey: 16_000,
                AVNumberOfChannelsKey: 1,
                AVEncoderAudioQualityKey: AVAudioQuality.high.rawValue
            ]
            recorder = try AVAudioRecorder(url: url, settings: settings)
            recordingURL = url
            recorder?.record()
            isRecording = true
        } catch {
            errorMessage = "Eroare pornire microfon: \(error.localizedDescription)"
        }
        #else
        errorMessage = "Înregistrarea vocală este disponibilă pe iPhone."
        #endif
    }

    func stopRecording() -> Data? {
        recorder?.stop()
        recorder = nil
        isRecording = false
        guard let url = recordingURL else { return nil }
        return try? Data(contentsOf: url)
    }
}
