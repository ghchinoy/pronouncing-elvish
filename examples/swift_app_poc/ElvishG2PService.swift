import Foundation
import AVFoundation

/// Request model representing the payload sent to the FastAPI backend
struct G2PRequest: Codable {
    let text: String
    let voice: String
    let speed: Double
}

/// Response model decoding the JSON returned by the FastAPI backend
struct G2PResponse: Codable {
    let status: String
    let cleanText: String
    let syllables: String
    let phonemes: String
    let audioUrl: String
    
    enum CodingKeys: String, CodingKey {
        case status
        case cleanText = "clean_text"
        case syllables
        case phonemes
        case audioUrl = "audio_url"
    }
}

/// A structured representation of a syllable for dynamic UI rendering
struct SyllableToken: Identifiable {
    let id = UUID()
    let text: String
    let isStressed: Bool
}

/// Main business logic layer orchestrating G2P server calls and native audio playback
class ElvishPronouncerViewModel: NSObject, ObservableObject, AVAudioPlayerDelegate {
    // Published states observed by the SwiftUI View
    @Published var inputText: String = "Namárië"
    @Published var selectedVoice: String = "af_sarah"
    @Published var speed: Double = 1.0
    
    @Published var syllablesRaw: String = ""
    @Published var syllablesStructured: [[SyllableToken]] = []
    @Published var phonemes: String = ""
    @Published var isSynthesizing: Bool = false
    @Published var errorMessage: String? = nil
    
    @Published var isPlaying: Bool = false
    @Published var hasAudio: Bool = false
    
    private var audioPlayer: AVAudioPlayer?
    private var downloadedAudioData: Data?
    
    /// Target API host. Change to your production Cloud Run URL when deploying!
    @Published var backendHost: String = "http://127.0.0.1:8080"
    
    /// Predefined voices supported by the Kokoro synthesis engine
    let voiceOptions = [
        ("Sarah (Female / Soft)", "af_sarah"),
        ("Bella (Female / Clear)", "af_bella"),
        ("Nicole (Female / Crisp)", "af_nicole"),
        ("Adam (Male / Warm)", "am_adam"),
        ("Michael (Male / Deep)", "am_michael")
    ]
    
    /// Sends a G2P request to the server, parses the syllables/stress patterns,
    /// and triggers immediate download and playback of the generated WAV audio.
    func synthesizeAndPlay() {
        let cleanInput = inputText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleanInput.isEmpty else {
            errorMessage = "Please enter some Elvish text to pronounce."
            return
        }
        
        DispatchQueue.main.async {
            self.isSynthesizing = true
            self.errorMessage = nil
            self.hasAudio = false
            self.isPlaying = false
        }
        
        guard let url = URL(string: "\(backendHost)/api/g2p") else {
            DispatchQueue.main.async {
                self.errorMessage = "Invalid server host URL."
                self.isSynthesizing = false
            }
            return
        }
        
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        
        let payload = G2PRequest(text: cleanInput, voice: selectedVoice, speed: speed)
        
        do {
            request.httpBody = try JSONEncoder().encode(payload)
        } catch {
            DispatchQueue.main.async {
                self.errorMessage = "Internal serialisation error: \(error.localizedDescription)"
                self.isSynthesizing = false
            }
            return
        }
        
        URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            guard let self = self else { return }
            
            if let error = error {
                DispatchQueue.main.async {
                    self.errorMessage = "Connection error. Make sure your FastAPI backend is running! Details: \(error.localizedDescription)"
                    self.isSynthesizing = false
                }
                return
            }
            
            if let httpResponse = response as? HTTPURLResponse, !(200...299).contains(httpResponse.statusCode) {
                let serverMsg = data.flatMap { String(data: $0, encoding: .utf8) } ?? "HTTP \(httpResponse.statusCode)"
                DispatchQueue.main.async {
                    self.errorMessage = "Server error (\(httpResponse.statusCode)): \(serverMsg)"
                    self.isSynthesizing = false
                }
                return
            }

            guard let data = data else {
                DispatchQueue.main.async {
                    self.errorMessage = "Received empty response from G2P service."
                    self.isSynthesizing = false
                }
                return
            }
            
            do {
                let g2pResponse = try JSONDecoder().decode(G2PResponse.self, from: data)
                
                // Parse syllable groupings for rich styling
                let structured = self.parseSyllables(g2pResponse.syllables)
                
                DispatchQueue.main.async {
                    self.syllablesRaw = g2pResponse.syllables
                    self.syllablesStructured = structured
                    self.phonemes = g2pResponse.phonemes
                    
                    // Proceed to download audio file
                    self.downloadAndPlayAudio(relativePath: g2pResponse.audioUrl)
                }
            } catch {
                DispatchQueue.main.async {
                    self.isSynthesizing = false
                    if let rawResponse = String(data: data, encoding: .utf8) {
                        self.errorMessage = "Server returned an error: \(rawResponse)"
                    } else {
                        self.errorMessage = "Failed to parse API response: \(error.localizedDescription)"
                    }
                }
            }
        }.resume()
    }
    
    /// Downloads the temporary synthesized WAV file from the server cache
    private func downloadAndPlayAudio(relativePath: String) {
        guard let fullAudioURL = URL(string: "\(backendHost)\(relativePath)") else {
            DispatchQueue.main.async {
                self.errorMessage = "Failed to construct audio URL."
                self.isSynthesizing = false
            }
            return
        }
        
        URLSession.shared.downloadTask(with: fullAudioURL) { [weak self] localURL, response, error in
            guard let self = self else { return }
            
            DispatchQueue.main.async {
                self.isSynthesizing = false
            }
            
            if let error = error {
                DispatchQueue.main.async {
                    self.errorMessage = "Failed to fetch audio stream: \(error.localizedDescription)"
                }
                return
            }
            
            if let httpResponse = response as? HTTPURLResponse, !(200...299).contains(httpResponse.statusCode) {
                DispatchQueue.main.async {
                    self.errorMessage = "Audio download failed with HTTP \(httpResponse.statusCode)."
                }
                return
            }

            guard let localURL = localURL else {
                DispatchQueue.main.async {
                    self.errorMessage = "Audio download finished with no file location."
                }
                return
            }
            
            do {
                let audioData = try Data(contentsOf: localURL)
                
                #if os(iOS)
                // Configure iOS Audio Session to play audio even in silent mode
                let session = AVAudioSession.sharedInstance()
                try session.setCategory(.playback, mode: .default)
                try session.setActive(true)
                #endif
                
                DispatchQueue.main.async {
                    self.downloadedAudioData = audioData
                    self.hasAudio = true
                    self.playNativeAudio()
                }
            } catch {
                DispatchQueue.main.async {
                    self.errorMessage = "Failed to parse audio payload: \(error.localizedDescription)"
                }
            }
        }.resume()
    }
    
    /// Instantiates the AVAudioPlayer and plays the binary audio stream
    func playNativeAudio() {
        guard let data = downloadedAudioData else { return }
        
        do {
            self.audioPlayer = try AVAudioPlayer(data: data)
            self.audioPlayer?.delegate = self
            self.audioPlayer?.play()
            self.isPlaying = true
        } catch {
            self.errorMessage = "AVAudioPlayer playback failed: \(error.localizedDescription)"
        }
    }
    
    /// Toggles pause and resume
    func togglePlayback() {
        guard let player = audioPlayer else { return }
        if player.isPlaying {
            player.pause()
            isPlaying = false
        } else {
            player.play()
            isPlaying = true
        }
    }
    
    /// Stops playback and resets state
    func stopPlayback() {
        audioPlayer?.stop()
        audioPlayer?.currentTime = 0
        isPlaying = false
    }
    
    /// Internal helper: Converts "na.MÁ.ri.ë  la.SÉ.li" into an array of SyllableTokens grouped by word
    private func parseSyllables(_ syllablesString: String) -> [[SyllableToken]] {
        // Words are split by double spaces in the FastAPI response
        let words = syllablesString.components(separatedBy: "  ")
        
        return words.map { word in
            // Syllables within a word are split by dots
            let syllables = word.components(separatedBy: ".")
            return syllables.map { syll in
                // Syllables with stress are represented by having uppercase characters
                let isStressed = syll != syll.lowercased()
                return SyllableToken(text: syll, isStressed: isStressed)
            }
        }
    }
    
    // MARK: - AVAudioPlayerDelegate
    
    func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) {
        DispatchQueue.main.async {
            self.isPlaying = false
        }
    }
}
